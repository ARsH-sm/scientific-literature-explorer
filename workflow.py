"""The only workflow implementation; exported as `graph` for Agent Server."""

import json
from time import perf_counter

from langgraph.graph import END, START, StateGraph

from fixtures import fixture_counts, fixture_papers
from models import EXTRACTIVE_LABEL, GEMINI_LABEL, SearchInput, SearchState, validate_query
from openalex import OpenAlexError, fetch_papers, fetch_yearly_counts
from settings import setting
from summaries import InvalidReferences, extract_findings, gemini_response, usable_papers, validate_findings


def record(state: SearchState, node: str, detail: str, start: float) -> SearchState:
    return {"activity": [*state.get("activity", []), {
        "node": node, "detail": detail, "elapsed_ms": round((perf_counter() - start) * 1000, 2),
    }]}


def retrieve_papers(state: SearchState) -> SearchState:
    start = perf_counter()
    validate_query(state)
    mode = state.get("mode", "live")
    try:
        papers = fixture_papers(state) if mode == "fixture" else fetch_papers(state)
        status, error = ("ok" if papers else "empty"), ""
        detail = f"Retrieved {len(papers)} papers from {'synthetic fixtures' if mode == 'fixture' else 'OpenAlex'}."
    except OpenAlexError as exc:
        papers, status, error = [], "error", str(exc)
        detail = f"Paper request failed: {error}"
    # Reset run-specific fields in case Studio reuses a thread.
    return {"topic": state["topic"].strip(), "mode": mode, "papers": papers,
            "retrieval_status": status, "retrieval_error": error, "summary": [], "summary_label": "",
            "source_ids": [], "fallback_reason": "", "summary_note": "", "token_usage": {}, "llm_called": False,
            **record({}, "retrieve_papers", detail, start)}


def analyze_trends(state: SearchState) -> SearchState:
    start = perf_counter()
    try:
        counts = fixture_counts(state) if state["mode"] == "fixture" else fetch_yearly_counts(state)
        total = sum(counts.values())
        status, error = ("ok" if total else "empty"), ""
        source = "synthetic counts" if state["mode"] == "fixture" else "OpenAlex year groups"
        detail = f"Read {source}: {total:,} matches across {len(counts)} years."
    except OpenAlexError as exc:
        counts, status, error = {}, "error", str(exc)
        detail = f"Trend request failed: {error}"
    return {"yearly_counts": counts, "trend_status": status, "trend_error": error,
            **record(state, "analyze_trends", detail, start)}


def choose_summary_path(state: SearchState) -> SearchState:
    start = perf_counter()
    if not usable_papers(state["papers"]):
        route, why = "skip_summary", "No usable abstracts."
    elif state["mode"] == "fixture":
        route, why = "extractive_summary", "Offline Demo does not call providers."
    elif setting("GEMINI_API_KEY"):
        route, why = "gemini_summary", "Gemini is configured and abstracts are available."
    else:
        route, why = "extractive_summary", "No Gemini key is configured."
    return {"route": route, **record(state, "choose_summary_path", f"{route}: {why}", start)}


def extractive_summary(state: SearchState) -> SearchState:
    start = perf_counter()
    findings = extract_findings(state["topic"], state["papers"])
    return {"summary": findings, "summary_label": EXTRACTIVE_LABEL,
            "source_ids": sorted({ref for finding in findings for ref in finding["source_ids"]}),
            **record(state, "extractive_summary", f"Selected {len(findings)} verbatim abstract sentences.", start)}


def gemini_summary(state: SearchState) -> SearchState:
    start = perf_counter()
    abstracts = usable_papers(state["papers"])[:6]
    tokens = {}
    try:
        text, tokens = gemini_response(state["topic"], abstracts, setting("GEMINI_API_KEY"),
                                       setting("GEMINI_MODEL", "gemini-2.5-flash"))
        findings = validate_findings(json.loads(text), {paper["source_id"] for paper in abstracts})
    except (json.JSONDecodeError, InvalidReferences):
        reason = "Gemini returned invalid structured findings or source references."
    except Exception:
        # This boundary covers SDK, network, and auth errors. Never expose raw provider exceptions.
        reason = "Gemini request failed. Check the server's model, credentials, or connectivity."
    else:
        return {"summary": findings, "summary_label": GEMINI_LABEL, "llm_called": True, "token_usage": tokens,
                "source_ids": sorted({ref for finding in findings for ref in finding["source_ids"]}),
                **record(state, "gemini_summary", f"Validated {len(findings)} cited findings.", start)}
    return {"fallback_reason": reason, "llm_called": True, "token_usage": tokens,
            **record(state, "gemini_summary", f"{reason} Routed to extractive_summary.", start)}


def skip_summary(state: SearchState) -> SearchState:
    start = perf_counter()
    note = ("Paper retrieval failed; no abstracts were available to summarize."
            if state["retrieval_status"] == "error" else "No usable abstracts; summary provider skipped.")
    return {"summary_note": note, **record(state, "skip_summary", note, start)}


builder = StateGraph(SearchState, input_schema=SearchInput)
for node in (retrieve_papers, analyze_trends, choose_summary_path, extractive_summary, gemini_summary, skip_summary):
    builder.add_node(node.__name__, node)
builder.add_edge(START, "retrieve_papers")
builder.add_edge("retrieve_papers", "analyze_trends")
builder.add_edge("analyze_trends", "choose_summary_path")
builder.add_conditional_edges("choose_summary_path", lambda state: state["route"],
                              ["extractive_summary", "gemini_summary", "skip_summary"])
builder.add_conditional_edges("gemini_summary", lambda state: "fallback" if state.get("fallback_reason") else "done",
                              {"fallback": "extractive_summary", "done": END})
builder.add_edge("extractive_summary", END)
builder.add_edge("skip_summary", END)
graph = builder.compile()
