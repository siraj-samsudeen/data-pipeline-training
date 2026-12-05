"""The checker's private world: its own clock, its own POS server, a throwaway warehouse.

The checker never touches your .world/ or your own warehouse. It runs the commands from your
training.toml against a fresh copy of the world, with these environment variables set:

  POS_API_URL       where the Shop POS answers
  POS_API_KEY       the key it expects
  WAREHOUSE_PATH    the DuckDB file to load into
  CONTROL_DB_PATH   the SQLite file for the control plane (from lesson A05)
  LEASE_SECONDS     how long a lease lasts without a heartbeat (from lesson A06)
  SOUTH_PORT        the port your webhook receiver listens on (phase B)
"""
import atexit
import contextlib
import shutil
import json
import os
import shlex
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from pathlib import Path

WORK = Path(tempfile.mkdtemp(prefix="check-"))
atexit.register(shutil.rmtree, WORK, True)
os.environ["TOYWORLD_HOME"] = str(WORK / "world")

from toyworld import catalog, exports, model, state, truth  # noqa: E402  (after TOYWORLD_HOME is set)
from toyworld import api  # noqa: E402

import duckdb  # noqa: E402


class Fail(Exception):
    """A check that did not pass. The message says what was expected and what was found."""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class World:
    def __init__(self, config_path="training.toml", seed=7):
        self.config_path = Path(config_path).resolve()
        if not self.config_path.exists():
            raise SystemExit(f"No {config_path} here. Run `check` from your project folder; CURRICULUM.md shows what goes in training.toml.")
        self.config = tomllib.loads(self.config_path.read_text())
        self.project = self.config_path.parent
        self.seed = seed
        self.warehouse = WORK / "warehouse.duckdb"
        self.control = WORK / "control.db"
        self.port = free_port()
        self.south_port = free_port()
        self.server = None
        self.lease_seconds = 3

    # ---- world ----
    def start(self, clock):
        state.HOME.mkdir(parents=True, exist_ok=True)
        if not state.TRUTH.exists():
            model.build(state.TRUTH, seed=self.seed)
            exports.write_csvs(self.seed)
        state.save({"seed": self.seed, "clock": clock, "dials": dict(state.DEFAULT_DIALS)})
        exports.write_backoffice(state.today())
        state.REQUEST_LOG.unlink(missing_ok=True)
        if self.server is None:
            self.server = api.ThreadingHTTPServer(("127.0.0.1", self.port), api.Handler)
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def clock(self, day):
        s = state.load(); s["clock"] = day; state.save(s)
        exports.write_backoffice(state.today(s))

    def dial(self, **kw):
        s = state.load(); s["dials"].update(kw); state.save(s)

    def calm(self):
        s = state.load(); s["dials"] = dict(state.DEFAULT_DIALS); state.save(s)

    def push_south(self):
        """The South POS delivers every closed day it has not delivered yet to SOUTH_PORT."""
        s = state.load()
        s["pos_b_url"] = f"http://127.0.0.1:{self.south_port}/"
        return exports.push_south(s, state.today(s))

    def wait_for_port(self, port, proc, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            if proc.poll() is not None:
                raise Fail(f"The receiver exited (code {proc.returncode}) instead of listening. {proc.stderr.read()[-400:]}")
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    return
            time.sleep(0.2)
        raise Fail(f"Nothing listened on SOUTH_PORT ({port}) within {seconds}s. Does the receiver read SOUTH_PORT?")

    def requests(self):
        if not state.REQUEST_LOG.exists():
            return []
        return [json.loads(l) for l in state.REQUEST_LOG.read_text().splitlines()]

    def clear_requests(self):
        state.REQUEST_LOG.unlink(missing_ok=True)

    # ---- the trainee's commands ----
    def env(self):
        e = dict(os.environ)
        e.pop("TOYWORLD_HOME", None)
        e.update(POS_API_URL=f"http://127.0.0.1:{self.port}", POS_API_KEY=catalog.POS_A_KEY,
                 WAREHOUSE_PATH=str(self.warehouse), CONTROL_DB_PATH=str(self.control),
                 LEASE_SECONDS=str(self.lease_seconds), SOUTH_PORT=str(self.south_port),
                 BACKOFFICE_DB_PATH=str(state.OUT / "backoffice.db"), BUSINESS_FILES_DIR=str(state.OUT),
                 LANDING_DIR=str(WORK / "landing"))
        return e

    def command(self, name, **fmt):
        cmds = self.config.get("commands", {})
        if name not in cmds:
            raise Fail(f"training.toml has no [commands] {name} = \"...\". Add the command that does this job.")
        return cmds[name].format(**fmt)

    def run(self, name, timeout=180, **fmt):
        cmd = self.command(name, **fmt)
        t = time.time()
        try:
            p = subprocess.run(cmd, shell=True, cwd=self.project, env=self.env(), capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise Fail(f"`{cmd}` was still running after {timeout}s. Is it stuck waiting, or retrying forever?")
        p.seconds = time.time() - t
        p.cmd = cmd
        return p

    def start_bg(self, name, **fmt):
        cmd = self.command(name, **fmt)
        return subprocess.Popen(cmd, shell=True, cwd=self.project, env=self.env(), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, start_new_session=True)

    def kill(self, proc):
        """Pull the plug: SIGKILL the whole process group, no chance to clean up."""
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()

    def must_succeed(self, p, what):
        if p.returncode != 0:
            tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-15:])
            raise Fail(f"{what}: `{p.cmd}` exited with {p.returncode}.\n--- last lines of its output ---\n{tail}")

    # ---- reading results ----
    def sql(self, q, params=None):
        if not self.warehouse.exists():
            raise Fail(f"No warehouse file at WAREHOUSE_PATH. Does your load write to the path in WAREHOUSE_PATH?")
        with contextlib.closing(duckdb.connect(str(self.warehouse), read_only=True)) as con:
            try:
                return con.execute(q, params or []).fetchall()
            except duckdb.CatalogException as e:
                raise Fail(f"The warehouse is missing something the lesson asks for: {str(e).splitlines()[0]}")
            except duckdb.BinderException as e:
                raise Fail(f"A column the lesson asks for is missing or named differently: {str(e).splitlines()[0]}")

    def control_sql(self, q, params=()):
        if not self.control.exists():
            raise Fail("No control database at CONTROL_DB_PATH. Lesson A05 asks for one.")
        with contextlib.closing(sqlite3.connect(self.control, timeout=10)) as con:
            try:
                return con.execute(q, params).fetchall()
            except sqlite3.OperationalError as e:
                raise Fail(f"The control database is missing something the lesson asks for: {e}")

    def close(self):
        if self.server:
            self.server.shutdown()
