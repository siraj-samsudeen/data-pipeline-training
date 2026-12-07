"""The academy, driven over HTTP the way its page drives it."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def academy(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("academy")
    proj = tmp / "proj"
    shutil.copytree(ROOT / "reference" / "phase_a", proj)
    (proj / "training.toml").write_text((proj / "training.toml").read_text().replace("python ", f"{sys.executable} "))
    port = free_port()
    env = dict(os.environ, TOYWORLD_HOME=str(tmp / "world"))
    p = subprocess.Popen([sys.executable, "-m", "academy.server", "--port", str(port), "--project", str(proj), "--no-browser"],
                         cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(base + "/api/state", timeout=1)
            break
        except OSError:
            time.sleep(0.1)
    yield base, proj
    call(base, "/api/world", {"action": "stop"})
    p.terminate()
    p.wait(5)


def call(base, path, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_lessons_and_automatic_checks_are_listed(academy):
    base, _ = academy
    st = json.loads(call(base, "/api/state")[1])
    lessons = {l["id"]: l for ph in st["phases"] for l in ph["lessons"]}
    assert {"00", "a01", "b06", "b07", "d06", "x01"} <= set(lessons)
    assert lessons["a01"]["automatic"] and lessons["x01"]["automatic"] and not lessons["a09"]["automatic"]
    a01 = json.loads(call(base, "/api/lesson/a01")[1])
    assert "<strong>The need.</strong>" in a01["html"] and len(a01["questions"]) == 4 and a01["has_quiz"]


def test_world_buttons_run_the_world_commands(academy):
    base, _ = academy
    r = json.loads(call(base, "/api/world", {"action": "init", "clock": "2026-02-02"})[1])
    assert r["ok"] and r["command"].startswith("uv run world init")
    r = json.loads(call(base, "/api/world", {"action": "dial", "name": "flaky", "value": "0.2"})[1])
    assert r["command"] == "uv run world dial flaky 0.2"
    assert json.loads(call(base, "/api/state")[1])["world"]["dials"]["flaky"] == 0.2
    json.loads(call(base, "/api/world", {"action": "reset"})[1])
    assert json.loads(call(base, "/api/world", {"action": "serve"})[1])["ok"]
    req = urllib.request.Request("http://127.0.0.1:8700/today", headers={"X-Api-Key": "toy-pos-key-2026"})
    assert json.load(urllib.request.urlopen(req))["today"] == "2026-02-02"
    assert any(r["path"] == "/today" for r in json.loads(call(base, "/api/requests")[1])["requests"])


def test_the_quiz_opens_the_check(academy):
    base, proj = academy
    assert "A01 LOCKED" in call(base, "/api/check/a01")[1]
    status, body = call(base, "/api/quiz/a01")
    assert status == 200 and "correct" not in body and "misunderstanding" not in body
    q = json.loads(body)
    assert len(q["questions"]) == 5 and not q["passed"] and q["explanations"] is None
    from checks import quiz
    right = {qu["id"]: next(o["id"] for o in qu["option"] if o.get("correct")) for qu in quiz.load("a01")["question"]}
    wrong = {**right, 1: next(o["id"] for o in quiz.load("a01")["question"][0]["option"] if not o.get("correct"))}
    r = json.loads(call(base, "/api/quiz/a01", {"answers": wrong})[1])
    assert not r["passed"] and [w["question"] for w in r["wrong"]] == [1]
    r = json.loads(call(base, "/api/quiz/a01", {"answers": right})[1])
    assert r["passed"] and r["attempt"] == 2
    q = json.loads(call(base, "/api/quiz/a01")[1])
    assert q["passed"] and len(q["explanations"]) == 5
    assert call(base, "/api/quiz/a01", {"answers": right}, {"Sec-Fetch-Site": "cross-site"})[0] == 403


def test_a_check_streams_and_records_progress(academy):
    base, proj = academy
    status, body = call(base, "/api/check/a01")
    assert status == 200 and "A01 PASS" in body and '"code": 0' in body
    assert "passed_at" in json.loads((proj / "progress.json").read_text())["lessons"]["a01"]
    assert call(base, "/api/notes", {"lesson": "a01", "notes": ["bronze keeps what the source said"]})[0] == 200
    assert call(base, "/api/signoff", {"lesson": "a01", "by": "Mentor"})[0] == 200
    e = json.loads((proj / "progress.json").read_text())["lessons"]["a01"]
    assert e["signed_off_by"] == "Mentor" and e["notes"] == ["bronze keeps what the source said"]


def test_other_sites_cannot_drive_it(academy):
    base, _ = academy
    assert call(base, "/api/world", {"action": "advance"}, {"Origin": "http://evil.example"})[0] == 403
    assert call(base, "/api/world", {"action": "advance"}, {"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert call(base, "/api/check/a01", None, {"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert call(base, "/static/../server.py")[0] == 404
    assert call(base, "/static/%2e%2e/server.py")[0] == 404
