"""Run with `python -m tests.dashboard_smoke` while local Agent Server is running."""

from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from models import EMPTY_TOPIC


def main() -> None:
    with patch.dict("os.environ", {"LANGGRAPH_SERVER_URL": "http://127.0.0.1:2024"}):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
        app.button[0].click().run()  # Load sample query
        app.button[1].click().run()  # Search via SDK and Agent Server
        assert not app.exception and not app.error
        assert app.session_state.result["route"] == "extractive_summary"
        assert any("[1](#fixture-source-1)" in item.value for item in app.markdown)
        assert app.get("vega_lite_chart")

        app.text_input[0].set_value(EMPTY_TOPIC)
        app.button[1].click().run()
        assert not app.exception and not app.error
        assert app.session_state.result["route"] == "skip_summary"

    with patch.dict("os.environ", {"LANGGRAPH_SERVER_URL": "http://127.0.0.1:1"}):
        app.button[1].click().run()
        assert not app.exception and any("Cannot reach Agent Server" in error.value for error in app.error)

    print("PASS: dashboard AppTest verified both server-backed fixture searches and the connection error.")


if __name__ == "__main__":
    main()
