"""Run both assignment inputs through Agent Server; --live adds a real smoke test."""

import argparse
import sys

from models import EMPTY_TOPIC, EXTRACTIVE_LABEL, SAMPLE_TOPIC, SearchState
from presentation import cited_finding
from server_client import AgentServerError, run_search


def report(result: SearchState) -> None:
    print(f"\n{result['topic']} ({result['start_year']}-{result['end_year']})")
    print("Mode: Synthetic fixtures (not OpenAlex data)" if result["mode"] == "fixture" else "Mode: Live Search")
    print(f"Papers: {len(result['papers'])} ({result['retrieval_status']})")
    for paper in result["papers"]:
        print(f"  [{paper['source_id']}] {paper['title']} ({paper['year']}) {paper['url']}")
    print(f"Yearly counts ({result['trend_status']}): {result['yearly_counts']}")
    for field in ("retrieval_error", "trend_error", "summary_note", "fallback_reason"):
        if result.get(field):
            print(result[field])
    if result["summary"]:
        print(result["summary_label"] + ":")
    for finding in result["summary"]:
        print("  - " + cited_finding(finding, result["papers"]))
    print(f"Summary route: {result['route']}")
    if not result["llm_called"]:
        print("No LLM call")
    elif result["token_usage"]:
        print(f"Gemini tokens: {result['token_usage']}")
    for event in result["activity"]:
        print(f"  {event['node']} ({event['elapsed_ms']:.2f} ms): {event['detail']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Also run the sample against OpenAlex.")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    base = {"start_year": 2020, "end_year": 2025, "mode": "fixture"}
    try:
        sample = run_search({**base, "topic": SAMPLE_TOPIC})
        report(sample)
        assert sample["retrieval_status"] == sample["trend_status"] == "ok"
        assert len(sample["papers"]) == 3 and sum(sample["yearly_counts"].values()) == 80
        assert sample["summary_label"] == EXTRACTIVE_LABEL and sample["summary"]
        assert all(
            finding["source_ids"] and all(f"[{ref}](#fixture-source-{ref})" in cited_finding(finding, sample["papers"])
                                          for ref in finding["source_ids"])
            for finding in sample["summary"]
        )
        assert not sample["llm_called"] and sample["activity"][-1]["node"] == "extractive_summary"

        empty = run_search({**base, "topic": EMPTY_TOPIC})
        report(empty)
        assert empty["retrieval_status"] == empty["trend_status"] == "empty"
        assert not empty["papers"] and not empty["summary"] and not empty["llm_called"]
        assert len(empty["yearly_counts"]) == 6 and not any(empty["yearly_counts"].values())
        assert [item["node"] for item in empty["activity"]] == [
            "retrieve_papers", "analyze_trends", "choose_summary_path", "skip_summary",
        ]
        print("\nPASS: both fixture cases verified through Agent Server.")
        if args.live:
            live = run_search({**base, "topic": SAMPLE_TOPIC, "mode": "live"})
            report(live)
            assert live["retrieval_status"] == live["trend_status"] == "ok", "a live OpenAlex request did not succeed"
            print("\nPASS: live OpenAlex paper and trend requests verified through Agent Server.")
    except (AgentServerError, AssertionError) as exc:
        print(f"FAIL: {exc or 'unexpected server result'}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
