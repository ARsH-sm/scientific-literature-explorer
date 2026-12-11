"""Typed, JSON-friendly values shared by the graph and its clients."""

from typing import Literal, TypedDict

from typing_extensions import NotRequired

SAMPLE_TOPIC = "potato leaf disease detection"
EMPTY_TOPIC = "zzzxqv-no-matching-paper-9837"
TREND_LABEL = "Matching publications indexed by OpenAlex"
EXTRACTIVE_LABEL = "Extractive summary from abstracts"
GEMINI_LABEL = "AI synthesis from abstracts"


class SearchInput(TypedDict):
    topic: str
    start_year: int
    end_year: int
    mode: NotRequired[Literal["live", "fixture"]]


class Paper(TypedDict):
    source_id: int
    title: str
    year: int
    authors: list[str]
    url: str
    abstract: str


class Finding(TypedDict):
    text: str
    source_ids: list[int]


class Activity(TypedDict):
    node: str
    detail: str
    elapsed_ms: float


class SearchState(SearchInput, total=False):
    papers: list[Paper]
    retrieval_status: Literal["ok", "empty", "error"]
    retrieval_error: str
    yearly_counts: dict[str, int]
    trend_status: Literal["ok", "empty", "error"]
    trend_error: str
    summary: list[Finding]
    summary_label: str
    source_ids: list[int]
    route: Literal["extractive_summary", "gemini_summary", "skip_summary"]
    summary_note: str
    fallback_reason: str
    llm_called: bool
    token_usage: dict[str, int]
    activity: list[Activity]


def validate_query(query: SearchInput) -> None:
    if not query.get("topic", "").strip():
        raise ValueError("Enter a non-blank topic.")
    start, end = query["start_year"], query["end_year"]
    if start > end:
        raise ValueError("Start year must not be after end year.")
    if not (1000 <= start <= end <= 9999) or end - start >= 100:
        raise ValueError("Use four-digit years and a range of at most 100 years.")
    if query.get("mode", "live") not in ("fixture", "live"):
        raise ValueError("Choose Live Search or Offline Demo.")
