"""Journal catalogue for the MU-Varna journals portal.

Each entry describes one journal and tells the scraper which portal(s) to
search. Two portals are in play:

  - "legacy" → https://journals.mu-varna.bg            (OJS 2.4.8.1)
  - "new"    → https://press-muv.com/<slug>/web/...    (OJS 3.x)
  - "both"   → check both portals (for migrated journals like SSM)

Add a journal here when the portal layout adds a new slug.
"""

from __future__ import annotations

JOURNALS: list[dict] = [
    {"name": "Scripta Scientifica Medica",                    "slug": "ssm",     "portals": "both"},
    {"name": "Scripta Scientifica Medicinae Dentalis",         "slug": "ssmd",    "portals": "legacy"},
    {"name": "Scripta Scientifica Pharmaceutica",              "slug": "ssp",     "portals": "legacy"},
    {"name": "Scripta Scientifica Salutis Publicae",           "slug": "sssp",    "portals": "legacy"},
    {"name": "Scripta Scientifica Vox Studentium",             "slug": "ssvs",    "portals": "legacy"},
    {"name": "Varna Medical Forum",                            "slug": "vmf",     "portals": "legacy"},
    {"name": "Journal of Varna Medical College",               "slug": "jmk",     "portals": "legacy"},
    {"name": "Bulgarian Review of Ophthalmology",              "slug": "bro",     "portals": "legacy"},
    {"name": "Health Economics and Management",                "slug": "hem",     "portals": "legacy"},
    {"name": "Heart - Lung (Varna)",                           "slug": "hl",      "portals": "legacy"},
    {"name": "International Bulletin of Otorhinolaryngology",  "slug": "orl",     "portals": "legacy"},
    {"name": "Actual Nephrology",                              "slug": "an",      "portals": "legacy"},
    {"name": "Adipobiology",                                   "slug": "adipo",   "portals": "legacy"},
    {"name": "Biomedical Reviews",                             "slug": "bmr",     "portals": "legacy"},
    {"name": "Annual for Hospital Pharmacy",                   "slug": "ahp",     "portals": "legacy"},
    {"name": "Social Medicine",                                "slug": "sm",      "portals": "legacy"},
    {"name": "Izvestia – Medicine and Ecology",                "slug": "isuvsme", "portals": "legacy"},
    {"name": "Izvestia – Economic Sciences",                   "slug": "isuvsin", "portals": "legacy"},
    {"name": "Izvestia – Cultural Heritage",                   "slug": "isuvknv", "portals": "legacy"},
    {"name": "Izvestia – Maritime Sciences",                   "slug": "isuvmn",  "portals": "legacy"},
    {"name": "Conference Proceedings",                         "slug": "conf",    "portals": "legacy"},
]


def get_journal(slug: str) -> dict | None:
    """Return the journal dict for a slug, or None if unknown."""
    for j in JOURNALS:
        if j["slug"] == slug:
            return j
    return None


def portals_for(slug: str) -> list[str]:
    """Return the list of portal codes to query for a given journal slug."""
    j = get_journal(slug)
    if not j:
        return []
    if j["portals"] == "both":
        return ["legacy", "new"]
    return [j["portals"]]
