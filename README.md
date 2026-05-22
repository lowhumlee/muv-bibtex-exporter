# MUV Journal BibTeX Exporter

A Streamlit web app that lets you browse the article archives of all Medical
University of Varna (MU-Varna) scientific journals, pick the articles you
want, and download them as a single `.bib` file ready for use in LaTeX,
Zotero, Mendeley, or any reference manager that imports BibTeX.

## Features

- **22 MU-Varna journals** supported — Scripta Scientifica Medica, Varna
  Medical Forum, Social Medicine, Heart-Lung, Adipobiology, and many more.
- **Two portals, one interface** — transparently fetches from both
  `journals.mu-varna.bg` (legacy, OJS 2.x) and `press-muv.com` (new, OJS 3.x).
- **Year-based browsing** — pick a year, see every article published that year.
- **Live filtering** by author, affiliation, or article type.
- **Grouping** by author, affiliation, or article type to spot batches quickly.
- **Per-article checkboxes** — pick exactly what you want.
- **Clean BibTeX output** with proper citation keys, page ranges, DOIs, ISSNs,
  and optional abstracts. Cyrillic-language articles get `langid = bulgarian`.

## Installation

```bash
git clone https://github.com/<your-username>/muv-bibtex-exporter
cd muv-bibtex-exporter
pip install -r requirements.txt
streamlit run app.py
```

Streamlit will open the app in your browser at `http://localhost:8501`.

## Usage

1. In the sidebar, pick a **Journal** and a **Year**.
2. Click **🔍 Load Articles**. The scraper fetches the issue archive,
   identifies issues matching the year, and pulls metadata for every article.
   Expect ~1 second per article (rate-limited to be polite to the institutional
   server).
3. The main panel shows a sortable table. Use **Group by** and the filter
   boxes to narrow down.
4. Tick the **✓** checkbox for articles you want. **Select All** /
   **Deselect All** buttons are available.
5. Optionally tick **Include abstracts**.
6. Click **📥 Download as .bib**.

## How it works

Both portals run Open Journal Systems (OJS) and embed
[Google Scholar `citation_*`](https://scholar.google.com/intl/en/scholar/inclusion.html#indexing)
and [Dublin Core](https://www.dublincore.org/specifications/dublin-core/dcmi-terms/)
`<meta>` tags in every article page. The scraper reads these tags from the
static HTML — no JavaScript execution, no API keys, no login required.

## Project structure

```
muv-bibtex-exporter/
├── app.py              # Streamlit UI
├── journals.py         # Journal catalogue (name, slug, which portal)
├── scraper.py          # HTTP + HTML parsing (issue archives, ToC, article metadata)
├── bibtex.py           # BibTeX record generation
├── requirements.txt
├── README.md
└── .streamlit/
    └── config.toml     # Theme and server settings
```

## Notes

- Scraping is **sequential and rate-limited** (0.5 s between requests, max 3
  retries with backoff on 5xx errors). Bulk-loading a year with 40+ articles
  takes ~30 s — Streamlit shows a live progress bar.
- Results are **cached for 1 hour** per (journal, year) combination, so
  re-selecting the same year is instant.
- For articles where the title is only in Cyrillic, the BibTeX includes
  `langid = {bulgarian}` so LaTeX engines can pick the right hyphenation.
- If an article page returns 4xx, it's silently skipped and reported in an
  expandable section at the top of the results.

## Deploying

The app is plain Streamlit — it deploys without modification on
[Streamlit Community Cloud](https://streamlit.io/cloud), Render, Railway,
Hugging Face Spaces, or any container host. Just point the host at
`app.py` and ensure it installs `requirements.txt`.

## License

MIT — see `LICENSE`.

## Contributing

Pull requests welcome. If a journal isn't listed in `journals.py`, open an
issue with the journal name and the slug shown in its URL
(`/index.php/<slug>/...`).

If MU-Varna migrates more journals to the new portal, update the `"portals"`
field for that journal from `"legacy"` to `"both"`.

## Acknowledgements

The journals scraped by this tool are published by the
[Medical University of Varna](https://mu-varna.bg/) — please cite the
original articles in your work.
