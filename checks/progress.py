"""progress.json in the trainee's project: which lessons passed their check, and which a mentor signed off.

The file is committed with the project, so a mentor reads it from the trainee's repository.
"""
import datetime as dt
import json
from pathlib import Path

FILE = "progress.json"


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(project=".") -> dict:
    p = Path(project) / FILE
    data = json.loads(p.read_text()) if p.exists() else {}
    data.setdefault("lessons", {})
    return data


def save(data: dict, project=".") -> None:
    p = Path(project) / FILE
    p.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def update(lesson: str, project=".", **fields) -> dict:
    data = load(project)
    data["lessons"].setdefault(lesson, {}).update(fields)
    save(data, project)
    return data


def status(entry: dict, automatic: bool) -> str:
    """done | passed (waiting for the explain-back) | quiz passed (building) | in progress | not started"""
    if entry.get("signed_off_by"):
        return "done"
    if automatic and entry.get("passed_at"):
        return "passed"
    if entry.get("quiz", {}).get("passed_at"):
        return "quiz passed"
    return "not started" if not entry else "in progress"
