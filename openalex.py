"""Two independent Works queries: ranked papers and aggregate year buckets."""

from urllib.parse import urlsplit

import requests

from models import Paper, SearchInput, validate_query
from settings import setting

WORKS_URL = "https://api.openalex.org/works"


class OpenAlexError(Exception):
    """A sanitized provider error that can be shown to the user."""


def _works(query: SearchInput, **params) -> dict:
    validate_query(query)
    key = setting("OPENALEX_API_KEY")
    try:
        response = requests.get(
            WORKS_URL,
            params={"search": query["topic"].strip(),
                    "filter": f"publication_year:{query['start_year']}-{query['end_year']}",
                    **params},
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=(4, 12),
            allow_redirects=False,
        )
    except requests.Timeout:
        raise OpenAlexError("OpenAlex timed out. Try again or use Offline Demo.") from None
    except requests.RequestException:
        raise OpenAlexError("Could not connect to OpenAlex. Check the server's network access.") from None
    if response.status_code != 200:
        advice = {
            401: "Check OPENALEX_API_KEY on the server.",
            403: "Check OpenAlex access and key activation.",
            429: "OpenAlex rate or usage limit reached. Try later or use Offline Demo.",
        }.get(response.status_code, "Try again or use Offline Demo.")
        raise OpenAlexError(f"OpenAlex returned HTTP {response.status_code}. {advice}")
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        raise OpenAlexError("OpenAlex returned invalid JSON data.") from None
    meta = data.get("meta")
    if isinstance(meta, dict) and meta.get("timed_out"):
        raise OpenAlexError("OpenAlex reported incomplete search results. Try a narrower topic.")
    return data


def reconstruct_abstract(index: dict[str, list[int]] | None) -> str:
    """The inverted index maps each word to its zero-based positions."""
    return " ".join(word for _, word in sorted(
        (position, word) for word, positions in (index or {}).items() for position in positions
    ))


def _source_url(doi: str | None, openalex_id: str) -> str:
    for url, host in ((doi, "doi.org"), (openalex_id, "openalex.org")):
        if url:
            parts = urlsplit(url)
            if parts.scheme == "https" and parts.netloc == host and parts.path.strip("/"):
                return url
    raise ValueError("No usable source URL")


def fetch_papers(query: SearchInput) -> list[Paper]:
    data = _works(query, per_page=10,
                  select="id,display_name,publication_year,authorships,doi,abstract_inverted_index")
    try:
        return [
            {"source_id": index, "title": work.get("display_name") or "Untitled work",
             "year": work["publication_year"], "url": _source_url(work.get("doi"), work["id"]),
             "authors": [name for item in (work.get("authorships") or [])
                         if (name := (item.get("author") or {}).get("display_name"))],
             "abstract": reconstruct_abstract(work.get("abstract_inverted_index"))}
            for index, work in enumerate(data["results"][:10], start=1)
        ]
    except (AttributeError, KeyError, TypeError, ValueError):
        raise OpenAlexError("OpenAlex returned an unexpected paper payload.") from None


def fetch_yearly_counts(query: SearchInput) -> dict[str, int]:
    data = _works(query, group_by="publication_year", per_page=100)
    counts = {str(year): 0 for year in range(query["start_year"], query["end_year"] + 1)}
    try:
        groups = data["group_by"]
        if not isinstance(groups, list):
            raise ValueError
        for group in groups:
            year = str(group["key"])
            if year not in counts or type(group["count"]) is not int or group["count"] < 0:
                raise ValueError
            counts[year] = group["count"]
        if sum(counts.values()) != data["meta"]["count"]:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise OpenAlexError("OpenAlex returned incomplete or invalid year buckets; no chart was inferred.") from None
    return counts
