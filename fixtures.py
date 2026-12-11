"""Invented examples: no bibliographic or empirical claims."""

from models import Paper, SAMPLE_TOPIC, SearchInput

_PAPERS: list[Paper] = [
    {"source_id": 1, "title": "A classroom baseline for potato leaf disease detection",
     "year": 2022, "authors": ["Synthetic example team A"], "url": "#fixture-source-1",
     "abstract": "This synthetic study compares a small convolutional network with a color-feature baseline for potato leaf disease detection. A separate field-image split illustrates how lighting changes can affect evaluation."},
    {"source_id": 2, "title": "Evaluating potato leaf classifiers under domain shift",
     "year": 2024, "authors": ["Synthetic example team B"], "url": "#fixture-source-2",
     "abstract": "This synthetic experiment evaluates potato leaf disease detection under changes in background and camera type. The example uses a farm-level split to avoid evaluating on near-duplicate images."},
    {"source_id": 3, "title": "An annotation checklist for potato leaf image datasets",
     "year": 2025, "authors": ["Synthetic example team C"], "url": "#fixture-source-3",
     "abstract": ""},
]
_COUNTS = {2020: 3, 2021: 6, 2022: 9, 2023: 15, 2024: 21, 2025: 26}


def _is_sample(query: SearchInput) -> bool:
    return query["topic"].strip().casefold() == SAMPLE_TOPIC


def fixture_papers(query: SearchInput) -> list[Paper]:
    return [paper.copy() for paper in _PAPERS
            if _is_sample(query) and query["start_year"] <= paper["year"] <= query["end_year"]]


def fixture_counts(query: SearchInput) -> dict[str, int]:
    return {str(year): _COUNTS.get(year, 0) if _is_sample(query) else 0
            for year in range(query["start_year"], query["end_year"] + 1)}
