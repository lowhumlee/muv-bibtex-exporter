"""BibTeX record generation from MUV article metadata dictionaries.

The input dicts come from `scraper.get_article_metadata`. Output is a single
well-formed BibTeX file as a string.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

# Words to skip when picking the title's "first significant word" for citation keys
_STOP_WORDS = {"a", "an", "the", "of", "in", "on", "for", "and", "with", "to", "by", "is", "are"}

# Treat these as English so we don't add langid
_ENGLISH_CODES = {"", "en", "en-us", "en_us", "english", "eng"}


def _ascii(s: str) -> str:
    """Drop diacritics so citation keys stay ASCII-clean."""
    return "".join(
        c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"
    )


def _is_cyrillic(s: str) -> bool:
    """Return True if the string contains Cyrillic characters."""
    return bool(re.search(r"[\u0400-\u04FF]", s))


def entry_type(article_type: str) -> str:
    """Map a DC.Type.articleType string to a BibTeX entry type."""
    t = (article_type or "").lower()
    if "conference" in t or "proceedings" in t or "abstract" in t:
        return "inproceedings"
    return "article"


class KeyGenerator:
    """Builds unique citation keys within an export batch.

    Reset by creating a new instance per batch — do not share across exports.
    """

    def __init__(self) -> None:
        self._used: set[str] = set()

    def make(self, meta: dict) -> str:
        # First-author last name — strip diacritics then strip non-ASCII letters
        if meta.get("authors"):
            first_author = meta["authors"][0]
            tokens = first_author.split()
            lastname_raw = tokens[-1] if tokens else "Unknown"
        else:
            lastname_raw = "Unknown"
        lastname = re.sub(r"[^A-Za-z]", "", _ascii(lastname_raw)) or "Unknown"

        # Year
        date = meta.get("date") or ""
        year = date[:4] if len(date) >= 4 and date[:4].isdigit() else "0000"

        # First significant word of title (ASCII letters only — Cyrillic falls through)
        title_ascii = _ascii(meta.get("title") or "")
        first_word = "Untitled"
        for w in re.split(r"\W+", title_ascii):
            w_clean = re.sub(r"[^A-Za-z]", "", w)
            if w_clean and w_clean.lower() not in _STOP_WORDS:
                first_word = w_clean.capitalize()
                break

        base = f"{lastname}{year}{first_word}"
        # Disambiguate
        key = base
        suffix = ord("b")
        while key in self._used:
            key = f"{base}_{chr(suffix)}"
            suffix += 1
        self._used.add(key)
        return key


# ─── Field-value formatting helpers ─────────────────────────────────────────


def _escape_braces(s: str) -> str:
    """Escape stray braces so BibTeX doesn't choke."""
    return s.replace("\\", "\\\\")


def _format_pages(meta: dict) -> str:
    fp = (meta.get("firstpage") or "").strip()
    lp = (meta.get("lastpage") or "").strip()
    if fp and lp and fp != lp:
        return f"{fp}--{lp}"
    if fp:
        return fp
    return ""


def _format_month(date: str) -> str:
    """Return the month as a 1-12 string, or empty string."""
    if len(date) >= 7 and date[4] in "/-":
        mm = date[5:7]
        if mm.isdigit():
            v = int(mm)
            if 1 <= v <= 12:
                return str(v)
    return ""


def _format_year(date: str) -> str:
    if len(date) >= 4 and date[:4].isdigit():
        return date[:4]
    return ""


# ─── Main BibTeX renderer ───────────────────────────────────────────────────


_FIELD_WIDTH = 12  # right-pad field names to this width before "="


def to_bibtex(meta: dict, key_gen: KeyGenerator, include_abstract: bool = False) -> str:
    """Render one BibTeX record from a metadata dict."""
    key = key_gen.make(meta)
    btype = entry_type(meta.get("article_type", ""))

    fields: list[tuple[str, str]] = []

    if meta.get("authors"):
        fields.append(("author", " and ".join(meta["authors"])))

    if meta.get("title"):
        # Double-brace to preserve capitalisation in BibTeX styles
        fields.append(("title", "{" + _escape_braces(meta["title"]) + "}"))

    if meta.get("journal"):
        fields.append(("journal", meta["journal"]))

    year = _format_year(meta.get("date", ""))
    if year:
        fields.append(("year", year))

    month = _format_month(meta.get("date", ""))
    if month:
        fields.append(("month", month))

    if meta.get("volume"):
        fields.append(("volume", str(meta["volume"])))
    if meta.get("issue"):
        fields.append(("number", str(meta["issue"])))

    pages = _format_pages(meta)
    if pages:
        fields.append(("pages", pages))

    if meta.get("doi"):
        fields.append(("doi", meta["doi"]))
    if meta.get("issn"):
        fields.append(("issn", meta["issn"]))
    if meta.get("url"):
        fields.append(("url", meta["url"]))
    if meta.get("keywords"):
        fields.append(("keywords", meta["keywords"]))

    # Language handling
    lang = (meta.get("language") or "").strip().lower()
    if lang and lang not in _ENGLISH_CODES:
        fields.append(("langid", lang))
    elif meta.get("title") and _is_cyrillic(meta["title"]) and "langid" not in dict(fields):
        # Title is Cyrillic but DC.Language wasn't set → assume Bulgarian
        fields.append(("langid", "bulgarian"))

    if include_abstract and meta.get("abstract"):
        # Wrap abstract in braces; collapse internal whitespace
        abs_clean = re.sub(r"\s+", " ", meta["abstract"]).strip()
        fields.append(("abstract", "{" + _escape_braces(abs_clean) + "}"))

    # Compose
    lines = [f"@{btype}{{{key},"]
    for name, value in fields:
        # If value already starts with { (e.g. title or abstract), don't double-wrap
        if value.startswith("{") and value.endswith("}"):
            rendered_value = value
        else:
            rendered_value = "{" + value + "}"
        lines.append(f"  {name:<{_FIELD_WIDTH}} = {rendered_value},")
    lines.append("}")
    return "\n".join(lines)


def records_to_bib(metas: Iterable[dict], include_abstract: bool = False) -> str:
    """Build a full .bib file from a sequence of article metadata dicts."""
    key_gen = KeyGenerator()
    records = [to_bibtex(m, key_gen, include_abstract=include_abstract) for m in metas]
    header = (
        "% Exported from MU-Varna Journal BibTeX Exporter\n"
        "% Source: https://journals.mu-varna.bg and https://press-muv.com\n"
        "\n"
    )
    return header + "\n\n".join(records) + "\n"
