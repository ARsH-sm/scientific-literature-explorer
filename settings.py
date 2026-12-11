"""Environment first, then local Streamlit TOML; never send secrets in graph input."""

import os
from pathlib import Path
import tomllib

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent


def setting(name: str, default: str = "") -> str:
    load_dotenv(ROOT / ".env")
    if value := os.getenv(name, "").strip():
        return value
    # The server is a separate process, so it cannot use st.secrets directly.
    try:
        with (ROOT / ".streamlit" / "secrets.toml").open("rb") as file:
            value = tomllib.load(file).get(name, "")
    except FileNotFoundError:
        return default
    return str(value).strip() or default
