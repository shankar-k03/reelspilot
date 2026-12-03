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
    expected_names = [
        _normalise(x) for x in re.split(r",|;| and |&", str(expected))
        if x.strip()
    ]
    found_names = [_normalise(x) for x in authors if x]
    if not expected_names or not found_names:
        return False
    found = " ".join(found_names)
    # Check surname and at least one recognizable name token.
    for name in expected_names:
        tokens = name.split()
        if not tokens:
            continue
        surname = tokens[-1]
        if surname not in found:
            continue
        if len(tokens) == 1 or any(token in found for token in tokens[:-1]):
            return True
    return False


def _year_matches(supplied, verified, tolerance):
    try:
        return not supplied or not verified or abs(int(supplied) - int(verified)) <= tolerance
    except (TypeError, ValueError):
        return True


def _verify_research(idea):
    doi = str(idea.get("source_doi") or "").strip()
    if doi:
        doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.I)
        response = requests.get(
            "https://api.crossref.org/works/" + quote(doi, safe="/"),
            headers=HEADERS, timeout=TIMEOUT,
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        items = [response.json().get("message", {})]
    else:
        response = requests.get(
            "https://api.crossref.org/works",
            params={
                "query.title": idea["source_title"],
                "rows": 8,
                "select": "title,author,DOI,published-print,published-online,URL",
            },
            headers=HEADERS, timeout=TIMEOUT,
        )
        response.raise_for_status()
        items = response.json().get("message", {}).get("items", [])

    for work in sorted(
        items,
        key=lambda item: _title_score(idea["source_title"], item.get("title", [])),
        reverse=True,
    ):
        titles = work.get("title", [])
        authors = [
            " ".join(part for part in (a.get("given", ""), a.get("family", "")) if part)
            for a in work.get("author", [])
        ]
        if _title_score(idea["source_title"], titles) < 0.72:
            continue
        if not _author_matches(idea["source_author"], authors):
            continue

        published = work.get("published-print") or work.get("published-online") or {}
        date_parts = published.get("date-parts", [[]])[0]
        verified_year = date_parts[0] if date_parts else None
        if not _year_matches(idea.get("source_year"), verified_year, 3):
            continue

        verified_doi = work.get("DOI")
        if not verified_doi:
            continue
        return {
            "source_doi": verified_doi,
            "source_url": "https://doi.org/" + verified_doi,
            "source_verified": True,
            "verified_source_title": (titles or [""])[0],
            "verified_source_year": verified_year,
        }
    return None


def _verify_book_openlibrary(idea):
    response = requests.get(
        "https://openlibrary.org/search.json",
        params={
            "title": idea["source_title"],
            "author": idea["source_author"],
            "limit": 10,
            "fields": "title,author_name,first_publish_year,key",
        },
        headers=HEADERS, timeout=TIMEOUT,
    )
    response.raise_for_status()
    docs = response.json().get("docs", [])
    for doc in sorted(
        docs,
        key=lambda item: _title_score(idea["source_title"], [item.get("title", "")]),
        reverse=True,
    ):
        title = doc.get("title", "")
        if _title_score(idea["source_title"], [title]) < 0.72:
            continue
        if not _author_matches(idea["source_author"], doc.get("author_name", [])):
            continue
        year = doc.get("first_publish_year")
        if not _year_matches(idea.get("source_year"), year, 5):
            continue
        key = doc.get("key")
        if key:
            return {
                "source_url": "https://openlibrary.org" + key,
                "source_verified": True,
                "verified_source_title": title,
                "verified_source_year": year,
            }
    return None


def _verify_book_googlebooks(idea):
    response = requests.get(
        "https://www.googleapis.com/books/v1/volumes",
        params={"q": 'intitle:"' + idea["source_title"] + '" inauthor:' + idea["source_author"],
                "maxResults": 10},
        headers=HEADERS, timeout=TIMEOUT,
    )
    response.raise_for_status()
    items = response.json().get("items", [])
    for item in sorted(
        items,
        key=lambda entry: _title_score(
            idea["source_title"],
            [entry.get("volumeInfo", {}).get("title", "")],
        ),
        reverse=True,
    ):
        info = item.get("volumeInfo", {})
        title = info.get("title", "")
        authors = info.get("authors", [])
        if _title_score(idea["source_title"], [title]) < 0.72:
            continue
        if not _author_matches(idea["source_author"], authors):
            continue
        year_text = str(info.get("publishedDate", ""))[:4]
        year = int(year_text) if year_text.isdigit() else None
        if not _year_matches(idea.get("source_year"), year, 5):
            continue
        link = info.get("infoLink") or info.get("canonicalVolumeLink")
        if link:
            return {
                "source_url": link,
                "source_verified": True,
                "verified_source_title": title,
                "verified_source_year": year,
            }
    return None


def _verify_book(idea):
    # Try both public catalogues; one may be temporarily unavailable or incomplete.
    errors = []
    for verifier in (_verify_book_openlibrary, _verify_book_googlebooks):
        try:
            result = verifier(idea)
            if result:
                return result
        except requests.RequestException as error:
            errors.append(str(error))
    if errors:
        print("Book catalogue lookup issue:", " | ".join(errors))
    return None


def verify_source(idea):
    """Return independently matched bibliographic metadata, or None."""
    evidence_type = str(idea.get("evidence_type", "")).lower().strip()
    category = str(idea.get("category", "")).lower().strip()
    try:
        if "book" in evidence_type or category in {"book", "book_summary", "book summary"}:
            return _verify_book(idea)
        if any(word in evidence_type for word in ("research", "study", "experiment", "paper")):
            return _verify_research(idea)
        print("Unsupported evidence type:", repr(evidence_type), "category:", repr(category))
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        print("Source verification lookup failed:", str(error))
    return None
