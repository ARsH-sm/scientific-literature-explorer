import json
from unittest.mock import Mock

import pytest
import requests

import openalex
import workflow
from fixtures import fixture_papers
from models import EMPTY_TOPIC, EXTRACTIVE_LABEL, GEMINI_LABEL, SAMPLE_TOPIC
from summaries import InvalidReferences, validate_findings

BASE = {"topic": SAMPLE_TOPIC, "start_year": 2020, "end_year": 2025}


@pytest.mark.parametrize("topic, expected", [(SAMPLE_TOPIC, "extractive_summary"), (EMPTY_TOPIC, "skip_summary")])
def test_fixture_routing_without_providers(monkeypatch, topic, expected):
    forbidden = Mock(side_effect=AssertionError("Fixture mode must not call providers"))
    for name in ("fetch_papers", "fetch_yearly_counts", "gemini_response", "setting"):
        monkeypatch.setattr(workflow, name, forbidden)
    result = workflow.graph.invoke({**BASE, "topic": topic, "mode": "fixture"})
    assert result["route"] == expected
    assert [event["node"] for event in result["activity"]] == [
        "retrieve_papers", "analyze_trends", "choose_summary_path", expected,
    ]
    assert bool(result["summary"]) == (expected == "extractive_summary")
    assert not result["llm_called"]
    forbidden.assert_not_called()


@pytest.mark.parametrize("refs", [[], [99], [1, 99], [True], ["1"], None])
def test_rejects_invalid_references(refs):
    with pytest.raises(InvalidReferences):
        validate_findings({"findings": [{"text": "Result", "source_ids": refs}]}, {1, 2})


def test_accepts_and_deduplicates_citations():
    assert validate_findings({"findings": [{"text": "Result", "source_ids": [2, 1, 2]}]}, {1, 2}) == [
        {"text": "Result", "source_ids": [2, 1]},
    ]


@pytest.mark.parametrize("outcome", ["no_key", "no_abstracts", "valid", "invalid", "error"])
def test_live_summary_paths(monkeypatch, outcome):
    papers = fixture_papers(BASE)
    if outcome == "no_abstracts":
        papers = [{**paper, "abstract": " "} for paper in papers]
    monkeypatch.setattr(workflow, "fetch_papers", lambda query: papers)
    monkeypatch.setattr(workflow, "fetch_yearly_counts", lambda query: {"2020": 8})
    monkeypatch.setattr(workflow, "setting", lambda name, default="": "configured" if outcome != "no_key" else "")
    # Source 3 belongs to a retrieved paper without an abstract and must not be citable.
    payload = {"findings": [{"text": "Test finding", "source_ids": [3 if outcome == "invalid" else 1]}]}
    provider = Mock(return_value=(json.dumps(payload), {"Total": 11}),
                    side_effect=RuntimeError("secret provider detail") if outcome == "error" else None)
    monkeypatch.setattr(workflow, "gemini_response", provider)
    result = workflow.graph.invoke({**BASE, "mode": "live"})
    assert result["papers"] == papers and result["yearly_counts"] == {"2020": 8}
    if outcome in ("no_key", "no_abstracts"):
        provider.assert_not_called()
        assert result["route"] == ("extractive_summary" if outcome == "no_key" else "skip_summary")
    else:
        assert result["route"] == "gemini_summary" and result["llm_called"]
        assert [paper["source_id"] for paper in provider.call_args.args[1]] == [1, 2]
    if outcome == "valid":
        assert result["summary_label"] == GEMINI_LABEL and result["source_ids"] == [1]
    if outcome in ("invalid", "error"):
        assert result["activity"][-1]["node"] == "extractive_summary"
        assert result["summary_label"] == EXTRACTIVE_LABEL
        assert result["fallback_reason"] and "secret provider detail" not in str(result)
    assert result["token_usage"] == ({"Total": 11} if outcome in ("valid", "invalid") else {})


@pytest.mark.parametrize("failed_request", [None, "papers", "trends", "both"])
def test_openalex_failure_is_not_zero_matches(monkeypatch, failed_request):
    params_seen = []

    def get(url, **kwargs):
        params = kwargs["params"]
        params_seen.append(params)
        grouped = "group_by" in params
        if failed_request == "both" or failed_request == ("trends" if grouped else "papers"):
            raise requests.Timeout
        return Mock(status_code=200, json=lambda: {"results": [], "group_by": [], "meta": {"count": 0}})

    monkeypatch.setattr(openalex.requests, "get", get)
    result = workflow.graph.invoke({**BASE, "mode": "live"})
    assert len(params_seen) == 2
    assert all(params["search"] == SAMPLE_TOPIC and params["filter"] == "publication_year:2020-2025"
               for params in params_seen)
    assert result["retrieval_status"] == ("error" if failed_request in ("papers", "both") else "empty")
    assert result["trend_status"] == ("error" if failed_request in ("trends", "both") else "empty")
    assert result["yearly_counts"] == ({} if result["trend_error"] else {str(y): 0 for y in range(2020, 2026)})
    assert result["route"] == "skip_summary"


def test_trend_failure_preserves_papers_and_summary(monkeypatch):
    monkeypatch.setattr(workflow, "fetch_papers", lambda query: fixture_papers(BASE))
    monkeypatch.setattr(workflow, "fetch_yearly_counts", Mock(side_effect=openalex.OpenAlexError("Timeout")))
    monkeypatch.setattr(workflow, "setting", lambda name: "")
    result = workflow.graph.invoke(BASE)
    assert result["papers"] and result["summary"] and result["trend_status"] == "error"


@pytest.mark.parametrize("overrides", [{"topic": "   "}, {"start_year": 2026}])
def test_invalid_inputs_do_not_request(monkeypatch, overrides):
    get = Mock()
    monkeypatch.setattr(openalex.requests, "get", get)
    with pytest.raises(ValueError):
        workflow.graph.invoke({**BASE, **overrides})
    get.assert_not_called()


def test_reconstructs_abstract_in_token_order():
    assert openalex.reconstruct_abstract({"test": [3], "a": [0, 2], "is": [1]}) == "a is a test"
