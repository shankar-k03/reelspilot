import re
from difflib import SequenceMatcher
from urllib.parse import quote

import requests

HEADERS = {"User-Agent": "ReelsPilot/1.0 (educational source verification)"}
TIMEOUT = 20


def _normalise(value):
    value = str(value or "").lower()
    value = re.sub(r"[^a-z0-9 ]+", " ", value)
    return " ".join(value.split())


def _title_score(expected, candidates):
    target = _normalise(expected)
    return max(
        (SequenceMatcher(None, target, _normalise(candidate)).ratio()
         for candidate in candidates if candidate),
        default=0.0,
    )


def _author_matches(expected, authors):
    expected_names = [_normalise(x) for x in re.split(r",|;| and ", expected) if x.strip()]
    if not expected_names:
        return False
    found = " ".join(_normalise(x) for x in authors)
    return any(
        name in found or name.split()[-1] in found
        for name in expected_names if name.split()
    )


def _verify_research(idea):
    doi = str(idea.get("source_doi") or "").strip()
    if doi:
        doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.I)
        url = "https://api.crossref.org/works/" + quote(doi, safe="/")
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        work = response.json().get("message", {})
    else:
        params = {
            "query.title": idea["source_title"],
            "rows": 5,
            "select": "title,author,DOI,published-print,published-online,URL",
        }
        response = requests.get(
            "https://api.crossref.org/works",
            params=params,
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        items = response.json().get("message", {}).get("items", [])
        if not items:
            return None
        work = max(
            items,
            key=lambda item: _title_score(
                idea["source_title"], item.get("title", [])
            ),
        )

    titles = work.get("title", [])
    authors = [
        " ".join(part for part in (a.get("given", ""), a.get("family", "")) if part)
        for a in work.get("author", [])
    ]
    if _title_score(idea["source_title"], titles) < 0.82:
        return None
    if not _author_matches(idea["source_author"], authors):
        return None

    published = work.get("published-print") or work.get("published-online") or {}
    date_parts = published.get("date-parts", [[]])[0]
    verified_year = date_parts[0] if date_parts else None
    supplied_year = idea.get("source_year")
    try:
        if supplied_year and verified_year and abs(int(supplied_year) - int(verified_year)) > 2:
            return None
    except (TypeError, ValueError):
        pass

    verified_doi = work.get("DOI") or doi
    if not verified_doi:
        return None
    return {
        "source_doi": verified_doi,
        "source_url": "https://doi.org/" + verified_doi,
        "source_verified": True,
        "verified_source_title": (titles or [""])[0],
        "verified_source_year": verified_year,
    }


def _verify_book(idea):
    response = requests.get(
        "https://openlibrary.org/search.json",
        params={
            "title": idea["source_title"],
            "author": idea["source_author"],
            "limit": 5,
            "fields": "title,author_name,first_publish_year,key",
        },
        headers=HEADERS,
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    docs = response.json().get("docs", [])
    if not docs:
        return None

    best = max(
        docs,
        key=lambda doc: _title_score(idea["source_title"], [doc.get("title", "")]),
    )
    if _title_score(idea["source_title"], [best.get("title", "")]) < 0.82:
        return None
    if not _author_matches(
        idea["source_author"], best.get("author_name", [])
    ):
        return None

    year = best.get("first_publish_year")
    supplied_year = idea.get("source_year")
    try:
        if supplied_year and year and abs(int(supplied_year) - int(year)) > 3:
            return None
    except (TypeError, ValueError):
        pass

    key = best.get("key")
    if not key:
        return None
    return {
        "source_url": "https://openlibrary.org" + key,
        "source_verified": True,
        "verified_source_title": best.get("title", ""),
        "verified_source_year": year,
    }


def verify_source(idea):
    """Return verified bibliographic metadata, or None when unverified."""
    evidence_type = str(idea.get("evidence_type", "")).lower().strip()
    try:
        if evidence_type in {"research", "study", "experiment"}:
            return _verify_research(idea)
        if evidence_type in {"book", "book_summary"}:
            return _verify_book(idea)
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None
    return None
