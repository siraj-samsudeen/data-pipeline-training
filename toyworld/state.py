"""Where the world lives on disk, its clock, and its dials."""
import datetime as dt
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(os.environ.get("TOYWORLD_HOME", ROOT / ".world"))
TRUTH = HOME / "truth.db"          # private: what really happened
STATE = HOME / "state.json"
OUT = HOME / "out"                 # what the business hands you: back office db and CSV files
REQUEST_LOG = HOME / "requests.log"

DEFAULT_DIALS = {
    "flaky": 0.0,        # share of POS API calls that fail with HTTP 500
    "rate_limit": 0,     # max POS API calls per 10 seconds (0 = unlimited); more get HTTP 429
    "slow_ms": 0,        # extra delay on every POS API call
    "outages": [],       # ["S03:2026-02-05"]: that store-day always answers HTTP 500
    "duplicates": 0.0,   # share of South POS webhook orders sent twice
    "shape": "",         # the Shop POS changes what it sends: new_field | renamed | string_numbers
}


def load() -> dict:
    if not STATE.exists():
        raise SystemExit("No world yet. Run: uv run world init")
    s = json.loads(STATE.read_text())
    s["dials"] = {**DEFAULT_DIALS, **s.get("dials", {})}
    return s


def save(s: dict) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=2))
    os.replace(tmp, STATE)


def today(s: dict | None = None) -> dt.date:
    return dt.date.fromisoformat((s or load())["clock"])
