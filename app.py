"""MU-Varna Journal BibTeX Exporter — Streamlit UI.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import datetime as _dt
from typing import Optional

import pandas as pd
import streamlit as st

import bibtex
import scraper
from journals import JOURNALS, get_journal, portals_for

# ─── Page setup ─────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="MUV Journal BibTeX Exporter",
    page_icon="📚",
    layout="wide",
)

CURRENT_YEAR = _dt.date.today().year
DEFAULT_YEAR = CURRENT_YEAR - 1
YEAR_RANGE = list(range(CURRENT_YEAR, 1999, -1))  # newest first

ARTICLE_TYPES_DEFAULT = [
    "All",
    "Reviews",
    "Original Articles",
    "Case Reports",
    "Letters",
    "Short Communications",
    "Editorial",
    "Conference Abstracts",
]

# ─── Caching ────────────────────────────────────────────────────────────────


@st.cache_data(ttl=3600, show_spinner=False)
def cached_scrape(slug: str, year: int, portals_tuple: tuple[str, ...]) -> tuple[list[dict], list[str]]:
    """Cached wrapper around scraper.scrape_year.

    The progress callback is intentionally not passed here because Streamlit's
    @cache_data hashes args. Progress is shown via a separate spinner.
    """
    return scraper.scrape_year(slug, year, list(portals_tuple))


# ─── Session state ──────────────────────────────────────────────────────────


def _init_state() -> None:
    st.session_state.setdefault("articles", [])
    st.session_state.setdefault("skipped", [])
    st.session_state.setdefault("loaded_slug", None)
    st.session_state.setdefault("loaded_year", None)
    st.session_state.setdefault("loaded_journal_name", None)
    st.session_state.setdefault("selection_df", None)


_init_state()


# ─── Sidebar ────────────────────────────────────────────────────────────────


with st.sidebar:
    st.title("📚 MUV BibTeX")
    st.caption("Medical University of Varna journal metadata → BibTeX")

    journal_names = [j["name"] for j in JOURNALS]
    journal_name = st.selectbox("Journal", journal_names, index=0)
    selected = next(j for j in JOURNALS if j["name"] == journal_name)
    slug = selected["slug"]

    year = st.selectbox("Year", YEAR_RANGE, index=YEAR_RANGE.index(DEFAULT_YEAR))

    load_clicked = st.button("🔍 Load Articles", type="primary", use_container_width=True)

    st.divider()
    st.caption("Sources")
    st.caption("• journals.mu-varna.bg (legacy)")
    st.caption("• press-muv.com (new, 2025+)")
    st.caption("")
    st.caption(f"Querying portals: **{', '.join(portals_for(slug))}**")


# ─── Load action ────────────────────────────────────────────────────────────


def _do_load(slug: str, year: int, journal_name: str) -> None:
    portals = portals_for(slug)
    progress_container = st.empty()
    status_container = st.empty()
    progress = progress_container.progress(0)
    status_container.info("Starting…")

    # Wrap scraper with manual progress because @st.cache_data can't take a callback
    def cb(current: int, total: int, status: str) -> None:
        pct = 0 if total == 0 else min(int(100 * current / total), 100)
        progress.progress(pct)
        status_container.info(status)

    try:
        # Run un-cached first to show progress, then store result
        results, skipped = scraper.scrape_year(slug, year, portals, progress_callback=cb)
    except Exception as exc:
        progress_container.empty()
        status_container.empty()
        st.error(f"Scrape failed: {exc}")
        return

    progress_container.empty()
    status_container.empty()

    st.session_state["articles"] = results
    st.session_state["skipped"] = skipped
    st.session_state["loaded_slug"] = slug
    st.session_state["loaded_year"] = year
    st.session_state["loaded_journal_name"] = journal_name
    st.session_state["selection_df"] = None  # force rebuild


if load_clicked:
    _do_load(slug, year, journal_name)


# ─── Main area ──────────────────────────────────────────────────────────────


articles: list[dict] = st.session_state["articles"]

if not articles:
    st.title("MU-Varna Journal BibTeX Exporter")
    st.write(
        "Pick a **journal** and **year** in the sidebar, then click "
        "**Load Articles** to fetch all article metadata for that year. "
        "You can then tick the articles you want and download them as a "
        "single `.bib` file."
    )
    st.info("No articles loaded yet.")
    st.stop()


# Header for loaded data
st.title(st.session_state["loaded_journal_name"])
st.caption(f"Year {st.session_state['loaded_year']}  ·  {len(articles)} articles found")

skipped = st.session_state.get("skipped") or []
if skipped:
    with st.expander(f"⚠️ {len(skipped)} article page(s) could not be fetched", expanded=False):
        for url in skipped:
            st.write(f"- {url}")


# ─── Filter / group controls ────────────────────────────────────────────────


st.subheader("Filter & group")

c1, c2, c3, c4 = st.columns([1, 1, 1, 1])
with c1:
    group_by = st.radio(
        "Group by",
        ["None", "Author", "Affiliation", "Article Type"],
        horizontal=False,
    )
with c2:
    f_author = st.text_input("Filter by author", "")
with c3:
    f_affil = st.text_input("Filter by affiliation", "")
with c4:
    # Build type options from actual loaded data plus defaults
    seen_types = sorted({(a.get("article_type") or "Unknown") for a in articles})
    type_options = ["All"] + [t for t in seen_types if t and t != "Unknown"]
    if "Unknown" in seen_types:
        type_options.append("Unknown")
    f_type = st.selectbox("Filter by article type", type_options, index=0)


def _matches_filters(a: dict) -> bool:
    if f_author:
        if not any(f_author.lower() in (au or "").lower() for au in a.get("authors", [])):
            return False
    if f_affil:
        if not any(f_affil.lower() in (i or "").lower() for i in a.get("institutions", [])):
            return False
    if f_type and f_type != "All":
        atype = a.get("article_type") or "Unknown"
        if atype != f_type:
            return False
    return True


filtered = [a for a in articles if _matches_filters(a)]


# ─── DataFrame for the editor ───────────────────────────────────────────────


def _build_df(items: list[dict]) -> pd.DataFrame:
    rows = []
    for a in items:
        authors_str = "; ".join(a.get("authors") or [])
        affil_str = (a.get("institutions") or [""])[0]
        vol_iss = "/".join([str(a.get("volume") or ""), str(a.get("issue") or "")]).strip("/")
        pages = ""
        fp, lp = a.get("firstpage"), a.get("lastpage")
        if fp and lp:
            pages = f"{fp}–{lp}"
        elif fp:
            pages = str(fp)
        doi = a.get("doi") or ""
        doi_url = f"https://doi.org/{doi}" if doi else ""

        rows.append(
            {
                "Select": False,
                "Title": a.get("title") or "",
                "Authors": authors_str,
                "Affiliation": affil_str,
                "Type": a.get("article_type") or "",
                "Vol/Issue": vol_iss,
                "Pages": pages,
                "DOI": doi_url,
                "_url": a.get("source_url") or a.get("url") or "",
            }
        )
    return pd.DataFrame(rows)


# Build dataframe; preserve user's existing checkbox state across re-filters
prev_df = st.session_state.get("selection_df")
df = _build_df(filtered)
if prev_df is not None and not prev_df.empty:
    prev_selected = set(prev_df.loc[prev_df["Select"], "_url"].tolist())
    df["Select"] = df["_url"].apply(lambda u: u in prev_selected)


# ─── Selection controls ─────────────────────────────────────────────────────


sc1, sc2, sc3, _ = st.columns([1, 1, 1, 4])
with sc1:
    if st.button("✅ Select All", use_container_width=True):
        df["Select"] = True
        st.session_state["selection_df"] = df
        st.rerun()
with sc2:
    if st.button("⬜ Deselect All", use_container_width=True):
        df["Select"] = False
        st.session_state["selection_df"] = df
        st.rerun()


# ─── Table — grouped or flat ────────────────────────────────────────────────


COL_CONFIG = {
    "Select": st.column_config.CheckboxColumn("✓", width="small", default=False),
    "Title": st.column_config.TextColumn("Title", width="large"),
    "Authors": st.column_config.TextColumn("Authors", width="medium"),
    "Affiliation": st.column_config.TextColumn("Affiliation", width="medium"),
    "Type": st.column_config.TextColumn("Type", width="small"),
    "Vol/Issue": st.column_config.TextColumn("Vol/Issue", width="small"),
    "Pages": st.column_config.TextColumn("Pages", width="small"),
    "DOI": st.column_config.LinkColumn("DOI", width="medium", display_text=r"doi\.org/.*"),
    "_url": None,  # hide
}

DISABLED_COLS = ["Title", "Authors", "Affiliation", "Type", "Vol/Issue", "Pages", "DOI"]


def _group_key(row: dict) -> str:
    if group_by == "Author":
        # First author
        a = (row.get("Authors") or "").split(";")[0].strip()
        return a or "(no author)"
    if group_by == "Affiliation":
        return row.get("Affiliation") or "(no affiliation)"
    if group_by == "Article Type":
        return row.get("Type") or "(no type)"
    return ""


if group_by == "None":
    edited = st.data_editor(
        df,
        column_config=COL_CONFIG,
        disabled=DISABLED_COLS,
        hide_index=True,
        use_container_width=True,
        key="editor_flat",
    )
else:
    # Group rows by the chosen key, render each as an expander
    df["_group"] = df.apply(lambda r: _group_key(r), axis=1)
    groups = df.groupby("_group", sort=True)
    edited_parts: list[pd.DataFrame] = []
    for group_name, group_df in groups:
        with st.expander(f"📂 {group_name}  ({len(group_df)} articles)", expanded=False):
            # Drop the temp _group column for display
            display_df = group_df.drop(columns=["_group"]).reset_index(drop=True)
            ed = st.data_editor(
                display_df,
                column_config=COL_CONFIG,
                disabled=DISABLED_COLS,
                hide_index=True,
                use_container_width=True,
                key=f"editor_grp_{group_name}",
            )
            edited_parts.append(ed)
    if edited_parts:
        edited = pd.concat(edited_parts, ignore_index=True)
    else:
        edited = df.drop(columns=["_group"], errors="ignore")

# Persist selection state so filter changes don't reset it
st.session_state["selection_df"] = edited


# ─── Selection summary + export ─────────────────────────────────────────────


selected_urls = set(edited.loc[edited["Select"], "_url"].tolist())
selected_metas = [a for a in articles if (a.get("source_url") or a.get("url")) in selected_urls]
n_selected = len(selected_metas)
n_total = len(articles)

st.markdown(f"### **{n_selected}** of {n_total} article(s) selected")

ex1, ex2 = st.columns([1, 3])
with ex1:
    include_abs = st.checkbox("Include abstracts", value=False)

if n_selected == 0:
    st.warning("Select at least one article to enable BibTeX export.")
else:
    bib_text = bibtex.records_to_bib(selected_metas, include_abstract=include_abs)
    file_name = f"{st.session_state['loaded_slug']}_{st.session_state['loaded_year']}_selected.bib"
    st.download_button(
        label=f"📥 Download {n_selected} record(s) as .bib",
        data=bib_text,
        file_name=file_name,
        mime="text/plain",
        type="primary",
    )
    with st.expander("Preview BibTeX output", expanded=False):
        st.code(bib_text, language="bibtex")
