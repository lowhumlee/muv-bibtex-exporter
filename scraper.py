"""HTTP fetching and HTML parsing for both MU-Varna OJS portals.

All metadata extraction comes from `<meta>` tags in the article page's <head>:
both OJS 2.x and 3.x emit Google Scholar `citation_*` tags and Dublin Core
`DC.*` tags. No JavaScript execution required.

Public functions:
  - get_issues_for_year(slug, year, portal) -> list[dict]
  - get_article_urls_from_issue(issue_url) -> list[str]
  - get_article_metadata(article_url) -> dict | None
  - scrape_year(slug, year, portals, progress_callback) -> list[dict]
"""

from __future__ import annotations

import re
import time
from typing import Callable, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# ─── Constants ──────────────────────────────────────────────────────────────

LEGACY_BASE = "https://journals.mu-varna.bg"
NEW_BASE = "https://press-muv.com"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 15
INTER_REQUEST_DELAY = 0.5  # seconds between article fetches
MAX_RETRIES = 3

# Regex for issue title strings like "Vol 56, No 1 (2024)" or "Том 12 (2023)"
YEAR_IN_TITLE_RE = re.compile(r"\((\d{4})\)")
ARTICLE_URL_RE = re.compile(r"/article/view/(\d+)/?$")
ISSUE_URL_RE = re.compile(r"/issue/view/(\d+)/?$")


# ─── HTTP layer ─────────────────────────────────────────────────────────────

_session: Optional[requests.Session] = None


def _get_session() -> requests.Session:
    global _session
    if _session is None:
        s = requests.Session()
        s.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.7,bg;q=0.5",
            }
        )
        _session = s
    return _session


def _fetch(url: str) -> Optional[BeautifulSoup]:
    """Fetch a URL with retries and return parsed soup, or None on failure.

    Retries on connection errors and 5xx status codes. Does NOT retry on 4xx.
    """
    session = _get_session()
    last_error: Optional[Exception] = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = session.get(url, timeout=REQUEST_TIMEOUT)
            if resp.status_code >= 500:
                last_error = RuntimeError(f"HTTP {resp.status_code}")
                time.sleep(2 ** attempt)
                continue
            if resp.status_code >= 400:
                # 4xx errors are permanent; do not retry
                return None
            return BeautifulSoup(resp.text, "html.parser")
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_error = exc
            if attempt < MAX_RETRIES - 1:
                time.sleep(2 ** attempt)
    return None


# ─── URL builders ───────────────────────────────────────────────────────────


def _archive_url(slug: str, portal: str) -> str:
    if portal == "legacy":
        return f"{LEGACY_BASE}/index.php/{slug}/issue/archive"
    elif portal == "new":
        return f"{NEW_BASE}/{slug}/web/index.php/{slug}/issue/archive"
    raise ValueError(f"Unknown portal: {portal}")


def _portal_base(portal: str, slug: str) -> str:
    if portal == "legacy":
        return LEGACY_BASE
    elif portal == "new":
        return f"{NEW_BASE}/{slug}/web"
    raise ValueError(f"Unknown portal: {portal}")


def _detect_portal(url: str) -> str:
    if NEW_BASE in url:
        return "new"
    return "legacy"


# ─── Issue archive parsing ──────────────────────────────────────────────────


def get_issues_for_year(slug: str, year: int, portal: str) -> list[dict]:
    """Return all issues of the given journal/portal published in the given year.

    Each returned dict has: issue_id (int), title (str), year (int), url (str),
    portal (str).
    """
    url = _archive_url(slug, portal)
    soup = _fetch(url)
    if soup is None:
        return []

    base = _portal_base(portal, slug)
    issues: list[dict] = []
    seen_ids: set[int] = set()

    # Find all anchors whose href matches /issue/view/<id>
    for a in soup.find_all("a", href=True):
        href = a["href"]
        m = ISSUE_URL_RE.search(href)
        if not m:
            continue
        issue_id = int(m.group(1))
        if issue_id in seen_ids:
            continue

        # Anchor text holds the title; if empty, look at the parent for context
        title = a.get_text(strip=True)
        if not title:
            parent = a.find_parent()
            if parent:
                title = parent.get_text(" ", strip=True)
        if not title:
            continue

        ym = YEAR_IN_TITLE_RE.search(title)
        if not ym:
            continue
        parsed_year = int(ym.group(1))
        if parsed_year != year:
            continue

        full_url = urljoin(base + "/", href.lstrip("/"))
        # Special handling: if href is already absolute, urljoin uses it
        if href.startswith("http"):
            full_url = href

        seen_ids.add(issue_id)
        issues.append(
            {
                "issue_id": issue_id,
                "title": title,
                "year": parsed_year,
                "url": full_url,
                "portal": portal,
            }
        )

    # Sort newest first by issue_id (proxy for chronological order)
    issues.sort(key=lambda x: -x["issue_id"])
    return issues


def get_available_years(slug: str, portal: str) -> list[int]:
    """Return a sorted list of all years that have at least one issue.

    Used to populate the year picker without hardcoding ranges.
    """
    url = _archive_url(slug, portal)
    soup = _fetch(url)
    if soup is None:
        return []
    years: set[int] = set()
    for a in soup.find_all("a", href=True):
        if not ISSUE_URL_RE.search(a["href"]):
            continue
        text = a.get_text(strip=True) or (
            a.find_parent().get_text(" ", strip=True) if a.find_parent() else ""
        )
        m = YEAR_IN_TITLE_RE.search(text)
        if m:
            years.add(int(m.group(1)))
    return sorted(years, reverse=True)


# ─── Issue ToC parsing ──────────────────────────────────────────────────────


def get_article_urls_from_issue(issue_url: str) -> list[str]:
    """Return absolute URLs of all articles linked from an issue's ToC page."""
    soup = _fetch(issue_url)
    if soup is None:
        return []

    portal = _detect_portal(issue_url)
    # Establish the absolute base for relative links
    if portal == "legacy":
        base = LEGACY_BASE
    else:
        # Strip back to the /web path on the new portal
        # e.g. https://press-muv.com/ssm/web/index.php/ssm/issue/view/12 → https://press-muv.com/ssm/web
        m = re.match(r"(https://press-muv\.com/[^/]+/web)", issue_url)
        base = m.group(1) if m else NEW_BASE

    urls: list[str] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not ARTICLE_URL_RE.search(href):
            continue
        full = href if href.startswith("http") else urljoin(base + "/", href.lstrip("/"))
        if full in seen:
            continue
        seen.add(full)
        urls.append(full)
    return urls


# ─── Article metadata parsing ───────────────────────────────────────────────


def _meta_all(soup: BeautifulSoup, name: str) -> list[str]:
    """All <meta name='name' content='...'> values."""
    out: list[str] = []
    for tag in soup.find_all("meta", attrs={"name": name}):
        content = tag.get("content", "").strip()
        if content:
            out.append(content)
    return out


def _meta_first(soup: BeautifulSoup, *names: str) -> str:
    """First non-empty meta content from any of the given names (in order)."""
    for n in names:
        vals = _meta_all(soup, n)
        if vals:
            return vals[0]
    return ""


def get_article_metadata(article_url: str) -> Optional[dict]:
    """Extract metadata from a single article page. Returns None on fetch failure."""
    soup = _fetch(article_url)
    if soup is None:
        return None

    authors = _meta_all(soup, "citation_author")
    institutions = _meta_all(soup, "citation_author_institution")

    # Pad institutions so it lines up with authors
    while len(institutions) < len(authors):
        institutions.append("")

    meta = {
        "title": _meta_first(soup, "citation_title", "DC.Title"),
        "authors": authors,
        "institutions": institutions,
        "journal": _meta_first(soup, "citation_journal_title", "DC.Source"),
        "date": _meta_first(soup, "citation_date", "DC.Date.issued", "DC.Date.created"),
        "volume": _meta_first(soup, "citation_volume", "DC.Source.Volume"),
        "issue": _meta_first(soup, "citation_issue", "DC.Source.Issue"),
        "firstpage": _meta_first(soup, "citation_firstpage"),
        "lastpage": _meta_first(soup, "citation_lastpage"),
        "doi": _meta_first(soup, "citation_doi", "DC.Identifier.DOI"),
        "issn": _meta_first(soup, "citation_issn", "DC.Source.ISSN"),
        "url": _meta_first(soup, "citation_abstract_html_url", "DC.Identifier.URI") or article_url,
        "keywords": _meta_first(soup, "DC.Subject", "citation_keywords"),
        "abstract": _meta_first(soup, "DC.Description"),
        "article_type": _meta_first(soup, "DC.Type.articleType"),
        "language": _meta_first(soup, "DC.Language"),
        "source_url": article_url,
    }
    return meta


# ─── Orchestration ──────────────────────────────────────────────────────────


def scrape_year(
    slug: str,
    year: int,
    portals: list[str],
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
) -> tuple[list[dict], list[str]]:
    """Scrape every article for a journal+year across the given portals.

    Returns a tuple of (article_metadata_list, skipped_url_list).
    The progress callback receives (current, total, status_message) and is
    invoked after every article fetch. It is also called once with
    (0, 0, "Finding issues…") at the very start.
    """
    if progress_callback:
        progress_callback(0, 0, "Finding issues…")

    # 1. Gather all issues across portals
    all_issues: list[dict] = []
    seen_keys: set[tuple[str, int]] = set()
    for portal in portals:
        for issue in get_issues_for_year(slug, year, portal):
            key = (portal, issue["issue_id"])
            if key in seen_keys:
                continue
            seen_keys.add(key)
            all_issues.append(issue)

    if not all_issues:
        if progress_callback:
            progress_callback(0, 0, "No issues found.")
        return [], []

    # 2. Gather all article URLs from those issues
    if progress_callback:
        progress_callback(0, 0, f"Reading {len(all_issues)} issue(s)…")
    article_urls: list[str] = []
    seen_urls: set[str] = set()
    for issue in all_issues:
        for url in get_article_urls_from_issue(issue["url"]):
            if url in seen_urls:
                continue
            seen_urls.add(url)
            article_urls.append(url)
        time.sleep(INTER_REQUEST_DELAY)

    if not article_urls:
        if progress_callback:
            progress_callback(0, 0, "Issues found but no articles inside them.")
        return [], []

    # 3. Fetch each article's metadata
    total = len(article_urls)
    results: list[dict] = []
    skipped: list[str] = []
    for i, url in enumerate(article_urls, start=1):
        if progress_callback:
            progress_callback(i, total, f"Fetching article {i}/{total}")
        meta = get_article_metadata(url)
        if meta is None:
            skipped.append(url)
        else:
            results.append(meta)
        if i < total:
            time.sleep(INTER_REQUEST_DELAY)

    # 4. Sort by issue then firstpage (numeric where possible)
    def _sort_key(m: dict) -> tuple:
        try:
            iss = int(m.get("issue") or 0)
        except ValueError:
            iss = 0
        try:
            page = int(m.get("firstpage") or 0)
        except ValueError:
            page = 0
        return (iss, page)

    results.sort(key=_sort_key)

    if progress_callback:
        progress_callback(total, total, f"Done. {len(results)} article(s) loaded.")

    return results, skipped
