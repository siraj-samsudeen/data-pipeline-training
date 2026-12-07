"""`academy`: the training in a browser, on your own machine.

  academy                          open the lessons; your project is the current folder (it has training.toml)
  academy --project ../my-pipeline choose your project folder
  academy --mentor ../trainees/*   the mentor's view: progress of every trainee's project folder

The browser only drives the same commands you can type: every button shows the command it runs.
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from checks import progress, quiz
from toyworld import state

from . import lessons as L
from . import markdown

KIT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).parent / "static"
SETTINGS = state.HOME / "academy.json"
POS_PORT = 8700

CFG = {"project": None, "mentor": []}
POS = {"proc": None}
CHECK = {"proc": None, "lesson": None}
_lock = threading.Lock()


def automatic_lessons():
    # In its own process: importing the checker would point this process's world at the checker's private copy.
    r = subprocess.run([sys.executable, "-m", "checks.cli", "--list"], capture_output=True, text=True, timeout=60)
    return set(r.stdout.split())


AUTO = set()


def port_open(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def world_cmd(*args):
    """The world CLI as the trainee would type it, and as we run it."""
    return "uv run world " + " ".join(a if a and " " not in a else json.dumps(a) for a in args), \
        [sys.executable, "-m", "toyworld.cli", *args]


def world_state():
    try:
        s = state.load()
    except SystemExit:
        return {"exists": False}
    running = port_open(POS_PORT)
    return {"exists": True, "clock": s["clock"], "dials": s["dials"], "south_url": s.get("pos_b_url"),
            "south_delivered_until": s.get("pos_b_pushed_until"), "pos_running": running,
            "pos_started_here": bool(POS["proc"] and POS["proc"].poll() is None),
            "pos_url": f"http://127.0.0.1:{POS_PORT}"}


def project_info():
    p = CFG["project"]
    if not p:
        return {"path": None, "ok": False, "why": "Choose your project folder."}
    path = Path(p)
    if not path.is_dir():
        return {"path": p, "ok": False, "why": "That folder does not exist."}
    if not (path / "training.toml").exists():
        return {"path": p, "ok": False, "why": "No training.toml there yet. Lesson A01 asks you to make one."}
    return {"path": str(path.resolve()), "ok": True}


def phases_summary():
    prog = progress.load(CFG["project"]) if project_info()["ok"] else {"lessons": {}}
    out = []
    for ph in L.load():
        out.append({"id": ph["id"], "title": ph["title"], "lessons": [
            {"id": l["id"], "title": l["title"], "automatic": l["id"] in AUTO,
             "status": progress.status(prog["lessons"].get(l["id"], {}), l["id"] in AUTO)} for l in ph["lessons"]]})
    return out


def lesson_link(target):
    """Links between lesson files become in-app routes; everything else is left alone."""
    m = re.match(r"(?:lessons/)?([0-9A-Za-z]+)-[\w-]+\.md$", target)
    if m:
        return f"#/phase/{m.group(1).lower()}"
    if target.endswith("CURRICULUM.md"):
        return "#/overview"
    return target


def lesson_payload(lid):
    for ph in L.load():
        for l in ph["lessons"]:
            if l["id"] == lid:
                prog = progress.load(CFG["project"]).get("lessons", {}).get(lid, {}) if project_info()["ok"] else {}
                return {"id": lid, "title": l["title"], "phase": ph["id"], "phase_title": ph["title"],
                        "html": markdown.render(l["body"], lesson_link), "questions": l["questions"],
                        "automatic": lid in AUTO, "progress": prog, "has_quiz": quiz.exists(lid),
                        "quiz_command": f"cd {project_info().get('path') or '<your project>'} && uv run --project {KIT} check quiz {lid}",
                        "check_command": f"cd {project_info().get('path') or '<your project>'} && uv run --project {KIT} check {lid}"}
    return None


def phase_payload(pid):
    for ph in L.load():
        if ph["id"] == pid:
            return {"id": pid, "title": ph["title"], "html": markdown.render(ph["intro"], lesson_link),
                    "lessons": [{"id": l["id"], "title": l["title"]} for l in ph["lessons"]]}
    return None


def mentor_payload():
    rows = []
    for d in CFG["mentor"]:
        path = Path(d)
        prog = progress.load(path)
        try:
            last = subprocess.run(["git", "-C", str(path), "log", "-1", "--format=%cs %s"], capture_output=True,
                                  text=True, timeout=5).stdout.strip()
        except Exception:
            last = ""
        rows.append({"name": path.resolve().name, "path": str(path.resolve()), "last_commit": last,
                     "lessons": {k: progress.status(v, k in AUTO) for k, v in prog["lessons"].items()},
                     "quizzes": {k: quiz.summary(v) for k, v in prog["lessons"].items() if v.get("quiz")}})
    return {"trainees": rows, "phases": phases_summary()}


def save_settings():
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps({"project": CFG["project"]}))


class Handler(BaseHTTPRequestHandler):
    server_version = "Academy/1.0"

    def log_message(self, *a):
        pass

    def _json(self, body, code=200):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path):
        types = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
        if not path.is_file():
            return self._json({"error": "not found"}, 404)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", types.get(path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def _local_only(self):
        """Pages from other sites open in your browser must not drive your machine: refuse cross-site
        requests, and requests to any host name but this machine's (DNS rebinding)."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        site = self.headers.get("Sec-Fetch-Site", "same-origin")
        if host.split(":")[0] not in ("127.0.0.1", "localhost") or site not in ("same-origin", "none") \
                or (origin and urlparse(origin).netloc != host):
            self._json({"error": "refused: requests must come from the academy page itself"}, 403)
            return False
        return True

    def do_GET(self):
        if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return self._json({"error": "refused"}, 403)
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = u.path
        if p in ("/", "/index.html"):
            return self._file(STATIC / "index.html")
        if p == "/mentor":
            return self._file(STATIC / "mentor.html")
        if p.startswith("/static/"):
            f = (STATIC / unquote(p[len("/static/"):])).resolve()
            return self._file(f) if f.is_relative_to(STATIC.resolve()) else self._json({"error": "not found"}, 404)
        if p == "/api/state":
            return self._json({"project": project_info(), "world": world_state(), "phases": phases_summary(),
                               "kit": str(KIT), "check_running": CHECK["lesson"] if CHECK["proc"] and CHECK["proc"].poll() is None else None})
        if p == "/api/overview":
            return self._json({"html": markdown.render((KIT / "CURRICULUM.md").read_text(), lesson_link)})
        if p.startswith("/api/lesson/"):
            r = lesson_payload(p.rsplit("/", 1)[1])
            return self._json(r) if r else self._json({"error": "no such lesson"}, 404)
        if p.startswith("/api/phase/"):
            r = phase_payload(p.rsplit("/", 1)[1])
            return self._json(r) if r else self._json({"error": "no such phase"}, 404)
        if p == "/api/requests":
            after = float(q.get("after", 0))
            rows = []
            if state.REQUEST_LOG.exists():
                for line in state.REQUEST_LOG.read_text().splitlines()[-300:]:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r["at"] > after:
                        rows.append(r)
            return self._json({"requests": rows[-200:]})
        if p.startswith("/api/quiz/"):
            lid = p.rsplit("/", 1)[1]
            if not quiz.exists(lid):
                return self._json({"error": "this lesson has no quiz"}, 404)
            entry = progress.load(CFG["project"])["lessons"].get(lid, {}) if project_info()["ok"] else {}
            done = bool(entry.get("quiz", {}).get("passed_at"))
            return self._json({"questions": quiz.public(lid), "passed": done,
                               "attempts": len(entry.get("quiz", {}).get("attempts", [])),
                               "explanations": quiz.explanations(lid) if done else None})
        if p == "/api/mentor":
            return self._json(mentor_payload())
        if p.startswith("/api/check/"):
            if not self._local_only():
                return
            return self._stream_check(p.rsplit("/", 1)[1])
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        if not self._local_only():
            return
        p = urlparse(self.path).path
        b = self._body()
        if p == "/api/project":
            CFG["project"] = os.path.expanduser(b.get("path", "")) or None
            save_settings()
            return self._json(project_info())
        if p == "/api/world":
            return self._json(self._world(b))
        if p == "/api/notes":
            if not project_info()["ok"]:
                return self._json({"error": project_info()["why"]}, 400)
            progress.update(b["lesson"], notes=b.get("notes", []), notes_saved_at=progress.now(), project=CFG["project"])
            return self._json({"ok": True})
        if p == "/api/signoff":
            if not project_info()["ok"]:
                return self._json({"error": project_info()["why"]}, 400)
            by = (b.get("by") or "").strip()
            if not by:
                return self._json({"error": "Who is signing off?"}, 400)
            progress.update(b["lesson"], signed_off_by=by, signed_off_at=progress.now(), project=CFG["project"])
            return self._json({"ok": True, "command": f"uv run --project {KIT} check signoff {b['lesson']} --by {by}"})
        if p.startswith("/api/quiz/"):
            lid = p.rsplit("/", 1)[1]
            if not quiz.exists(lid):
                return self._json({"error": "this lesson has no quiz"}, 404)
            if not project_info()["ok"]:
                return self._json({"error": project_info()["why"]}, 400)
            r = quiz.grade(lid, b.get("answers", {}), CFG["project"])
            return self._json(r, 200 if r["ok"] else 400)
        if p == "/api/check/stop":
            if CHECK["proc"] and CHECK["proc"].poll() is None:
                CHECK["proc"].terminate()
            return self._json({"ok": True})
        return self._json({"error": "not found"}, 404)

    def _world(self, b):
        a = b.get("action")
        if a == "serve":
            if port_open(POS_PORT):
                return {"ok": True, "command": "uv run world serve", "output": "The Shop POS is already running."}
            shown, cmd = world_cmd("serve", "--port", str(POS_PORT))
            log = open(state.HOME / "pos.log", "w")
            POS["proc"] = subprocess.Popen(cmd, cwd=KIT, stdout=log, stderr=subprocess.STDOUT)
            for _ in range(100):
                if POS["proc"].poll() is not None:
                    return {"ok": False, "command": shown, "output": (state.HOME / "pos.log").read_text()[-2000:]}
                if port_open(POS_PORT):
                    break
                time.sleep(0.1)
            return {"ok": port_open(POS_PORT), "command": shown, "output": f"Shop POS listening on http://127.0.0.1:{POS_PORT}"}
        if a == "stop":
            if POS["proc"] and POS["proc"].poll() is None:
                POS["proc"].terminate(); POS["proc"].wait(5)
                return {"ok": True, "command": "Ctrl+C in the terminal running `uv run world serve`", "output": "Shop POS stopped."}
            return {"ok": False, "command": "", "output": "The Shop POS was started outside the academy; stop it where it runs (Ctrl+C)."}
        args = {
            "init": lambda: ["init"] + (["--clock", b["clock"]] if b.get("clock") else []),
            "advance": lambda: ["advance", str(int(b.get("days", 1)))],
            "clock": lambda: ["clock", b["date"]],
            "dial": lambda: ["dial", b["name"], str(b.get("value", ""))],
            "reset": lambda: ["dial", "reset"],
            "outage": lambda: ["outage", b["store_day"]] + (["--off"] if b.get("off") else []),
            "south-url": lambda: ["south-url", b["url"]],
            "south-push": lambda: ["south-push"],
            "status": lambda: ["status"],
        }.get(a)
        if not args:
            return {"ok": False, "output": f"unknown action {a!r}"}
        shown, cmd = world_cmd(*args())
        with _lock:
            r = subprocess.run(cmd, cwd=KIT, capture_output=True, text=True, timeout=600)
        return {"ok": r.returncode == 0, "command": shown, "output": (r.stdout + r.stderr).strip()}

    def _stream_check(self, lesson):
        """Server-sent events: each line the checker prints, then its exit code."""
        info = project_info()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

        def send(event, data):
            self.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
            self.wfile.flush()

        try:
            if not info["ok"]:
                send("line", info["why"]); send("done", {"code": 2}); return
            if CHECK["proc"] and CHECK["proc"].poll() is None:
                send("line", f"A check of {CHECK['lesson'].upper()} is still running."); send("done", {"code": 2}); return
            env = dict(os.environ, PYTHONUNBUFFERED="1")
            CHECK["lesson"] = lesson
            CHECK["proc"] = proc = subprocess.Popen([sys.executable, "-m", "checks.cli", lesson], cwd=info["path"], env=env,
                                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            send("line", f"$ {lesson_payload(lesson)['check_command'] if lesson_payload(lesson) else 'check ' + lesson}")
            for line in proc.stdout:
                send("line", line.rstrip("\n"))
            proc.wait()
            send("done", {"code": proc.returncode})
        except (BrokenPipeError, ConnectionResetError):
            if CHECK["proc"] and CHECK["proc"].poll() is None:
                CHECK["proc"].terminate()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="academy", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="your project folder (default: the current folder if it has training.toml)")
    ap.add_argument("--mentor", nargs="*", help="trainees' project folders, for the mentor's view")
    ap.add_argument("--port", type=int, default=8600)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    AUTO.update(automatic_lessons())
    saved = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
    if a.project:
        CFG["project"] = a.project
    elif (Path.cwd() / "training.toml").exists():
        CFG["project"] = str(Path.cwd())
    else:
        CFG["project"] = saved.get("project")
    if CFG["project"]:
        CFG["project"] = str(Path(CFG["project"]).expanduser().resolve())
        if state.HOME.exists():
            save_settings()
    CFG["mentor"] = a.mentor or []
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}/" + ("mentor" if CFG["mentor"] else "")
    print(f"Training academy on {url}  (Ctrl+C to stop)", flush=True)
    if not a.no_browser:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if POS["proc"] and POS["proc"].poll() is None:
            POS["proc"].terminate()


if __name__ == "__main__":
    main()
