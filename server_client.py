"""Shared SDK client. Neither dashboard nor CLI imports the compiled graph."""

import httpx
from langgraph_sdk import get_sync_client

from models import SearchInput, SearchState, validate_query
from settings import setting

GRAPH_NAME = "literature_explorer"


class AgentServerError(Exception):
    pass


def run_search(query: SearchInput) -> SearchState:
    validate_query(query)
    url = setting("LANGGRAPH_SERVER_URL", "http://127.0.0.1:2024")
    api_key = setting("LANGGRAPH_SERVER_API_KEY")
    try:
        client = get_sync_client(url=url, api_key=api_key or None, timeout=httpx.Timeout(100, connect=5))
        result = client.runs.wait(None, GRAPH_NAME, input=query)
    except (httpx.RequestError, httpx.InvalidURL):
        raise AgentServerError("Cannot reach Agent Server, or the run timed out. Start `langgraph dev` and check LANGGRAPH_SERVER_URL.") from None
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        hint = ("Check LANGGRAPH_SERVER_API_KEY." if status in (401, 403)
                else "Check the server URL, graph registration, and Agent Server logs.")
        raise AgentServerError(f"Agent Server returned HTTP {status}. {hint}") from None
    except (ValueError, RuntimeError):
        raise AgentServerError("Agent Server could not complete the run. Check its logs.") from None
    if not isinstance(result, dict) or not result.get("activity"):
        raise AgentServerError("Agent Server returned no workflow result. Check its logs.")
    return result
