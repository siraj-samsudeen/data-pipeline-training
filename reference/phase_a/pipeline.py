"""Reference solution for phase A (mentors only). Plain Python + DuckDB + SQLite, no frameworks.

  python pipeline.py load
  python pipeline.py reload --from 2026-02-04 --to 2026-02-05
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

import duckdb

API = os.environ["POS_API_URL"]
KEY = os.environ["POS_API_KEY"]
WAREHOUSE = os.environ["WAREHOUSE_PATH"]
CONTROL = os.environ["CONTROL_DB_PATH"]
LEASE_SECONDS = float(os.environ.get("LEASE_SECONDS", "300"))
FIRST_DAY = dt.date(2026, 2, 1)
PENDING = {}  # watermarks to save once the run has finished cleanly


class SourceError(Exception):
    pass


class SchemaError(Exception):
    """The source sent something of a shape we do not know. Load nothing for that day; say so loudly."""


LINE_FIELDS = ("line_no", "item_code", "qty", "unit_price", "tax_rate")
SALT = os.environ.get("CUSTOMER_KEY_SALT", "training-salt")


def customer_key(phone):
    """A stable key for counting repeat customers. The phone number itself is never stored."""
    if not phone:
        return None
    return hashlib.sha256((SALT + "".join(ch for ch in phone if ch.isdigit())).encode()).hexdigest()[:16]


def clean_lines(bill):
    out = []
    for l in bill["lines"]:
        missing = [f for f in LINE_FIELDS if f not in l]
        if missing:
            raise SchemaError(f"bill {bill['bill_no']}: line has no {', '.join(missing)} (it has {', '.join(sorted(l))})")
        try:
            out.append([bill["store_id"], bill["bill_no"], int(l["line_no"]), l["item_code"],
                        float(l["qty"]), float(l["unit_price"]), float(l["tax_rate"])])
        except (TypeError, ValueError) as e:
            raise SchemaError(f"bill {bill['bill_no']}: {e}")
    return out


def get(path, tries=8):
    delay = 0.5
    for attempt in range(tries):
        req = urllib.request.Request(API + path, headers={"X-Api-Key": KEY})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(float(e.headers.get("Retry-After", 1)))
                continue
            if e.code >= 500 and attempt < tries - 1:
                time.sleep(delay); delay = min(delay * 2, 4)
                continue
            raise SourceError(f"{path}: HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == tries - 1:
                raise SourceError(f"{path}: {e}")
            time.sleep(delay); delay = min(delay * 2, 4)
    raise SourceError(f"{path}: gave up")


# ---------------------------------------------------------------- control plane

def control():
    c = sqlite3.connect(CONTROL, timeout=30, isolation_level=None)
    c.executescript("""
    create table if not exists run(run_id text primary key, started_at text, finished_at text, status text, heartbeat_at text);
    create table if not exists event(run_id text, store_id text, business_date text, status text, rows integer, error text, at text);
    create table if not exists lease(name text primary key, run_id text, expires_at real);
    create table if not exists watermark(name text primary key, value text);
    create view if not exists store_day_status as
      select store_id, business_date, case when status='ok' then 'loaded' else 'failed' end as state
      from (select *, row_number() over (partition by store_id, business_date order by at desc, rowid desc) rn from event)
      where rn = 1;
    """)
    return c


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def take_lease(c, run_id):
    c.execute("begin immediate")
    row = c.execute("select run_id, expires_at from lease where name='pos'").fetchone()
    if row and row[1] > time.time():
        c.execute("rollback")
        return False
    if row:  # the holder stopped renewing: it died
        c.execute("update run set status='died', finished_at=? where run_id=? and status='running'", (now(), row[0]))
    c.execute("insert or replace into lease values ('pos', ?, ?)", (run_id, time.time() + LEASE_SECONDS))
    c.execute("insert into run values (?, ?, null, 'running', ?)", (run_id, now(), now()))
    c.execute("commit")
    return True


def heartbeat(run_id, stop):
    c = sqlite3.connect(CONTROL, timeout=30, isolation_level=None)
    while not stop.wait(LEASE_SECONDS / 3):
        c.execute("update lease set expires_at=? where name='pos' and run_id=?", (time.time() + LEASE_SECONDS, run_id))
        c.execute("update run set heartbeat_at=? where run_id=?", (now(), run_id))


# ---------------------------------------------------------------- loading

def warehouse():
    w = duckdb.connect(WAREHOUSE)
    w.execute("""create schema if not exists bronze;
    create table if not exists bronze.pos_bills(store_id varchar, bill_no varchar, business_date date, billed_at timestamptz,
        status varchar, return_of varchar, version integer, updated_at timestamptz, payments json, customer_key varchar,
        loaded_at timestamptz,
        primary key(store_id, bill_no));
    create table if not exists bronze.pos_bill_lines(store_id varchar, bill_no varchar, line_no integer, item_code varchar,
        qty double, unit_price double, tax_rate double, primary key(store_id, bill_no, line_no));""")
    return w


def load_store_day(w, store, day):
    bills, page, pages = [], 1, 1
    while page <= pages:
        r = get(f"/bills?store={store}&date={day}&page={page}")
        bills += r["bills"]; pages = r["pages"]; page += 1
    lines = [l for b in bills for l in clean_lines(b)]  # before touching the warehouse
    w.execute("begin")
    w.execute("delete from bronze.pos_bill_lines where store_id=? and bill_no in (select bill_no from bronze.pos_bills where store_id=? and business_date=?)", [store, store, day])
    w.execute("delete from bronze.pos_bills where store_id=? and business_date=?", [store, day])
    if bills:
        w.executemany("insert into bronze.pos_bills values (?,?,?,?,?,?,?,?,?,?,now())",
                      [[b["store_id"], b["bill_no"], day, b["billed_at"], b["status"], b["return_of"], b["version"],
                        b["updated_at"], json.dumps(b["payments"]), customer_key(b.get("customer_phone"))] for b in bills])
        w.executemany("insert into bronze.pos_bill_lines values (?,?,?,?,?,?,?)", lines)
    w.execute("commit")
    return len(bills)


def run(todo_fn):
    c = control()
    run_id = uuid.uuid4().hex[:12]
    if not take_lease(c, run_id):
        print("Another run holds the lease; stopping.")
        return 0
    stop = threading.Event()
    threading.Thread(target=heartbeat, args=(run_id, stop), daemon=True).start()
    failed = 0
    try:
        today = dt.date.fromisoformat(get("/today")["today"])
        stores = [s["store_id"] for s in get("/stores")["stores"]]
        todo = todo_fn(c, today, stores)
        w = warehouse()
        for store, day in todo:
            try:
                n = load_store_day(w, store, day)
                status, err = "ok", None
            except SourceError as e:
                n, status, err, failed = 0, "source_error", str(e), failed + 1
            except SchemaError as e:
                n, status, err, failed = 0, "schema_error", str(e), failed + 1
            c.execute("insert into event values (?,?,?,?,?,?,?)", (run_id, store, day, status, n, err, now()))
            print(f"{store} {day}: {status} {n}")
        w.close()
        final = "partial" if failed else "ok"
        if not failed and "changes" in PENDING:
            c.execute("insert or replace into watermark values ('changes', ?)", (PENDING["changes"],))
    except Exception as e:
        print("run failed:", e, file=sys.stderr)
        final, failed = "failed", 1
    stop.set()
    c.execute("update run set status=?, finished_at=? where run_id=?", (final, now(), run_id))
    c.execute("delete from lease where name='pos' and run_id=?", (run_id,))
    return 1 if failed else 0


def todo_load(c, today, stores):
    """Every closed store-day whose latest attempt is not 'ok', plus days the POS corrected since we last asked."""
    done = {(r[0], r[1]) for r in c.execute("select store_id, business_date from store_day_status where state='loaded'")}
    todo = [(s, d.isoformat()) for d in days(FIRST_DAY, today - dt.timedelta(days=1)) for s in stores
            if (s, d.isoformat()) not in done]
    since = (c.execute("select value from watermark where name='changes'").fetchone() or ["1900-01-01"])[0]
    changes = get(f"/changes?since={since}")["changes"]
    for ch in changes:
        k = (ch["store_id"], ch["date"])
        if k in done and k not in todo:
            todo.append(k)
    # The watermark moves only when the run ends with every store-day loaded (see run()); a run that dies
    # here must not forget the corrections it was about to apply.
    PENDING["changes"] = today.isoformat()
    return todo


def days(a, b):
    while a <= b:
        yield a
        a += dt.timedelta(days=1)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("load")
    r = sub.add_parser("reload"); r.add_argument("--from", dest="f", required=True); r.add_argument("--to", required=True)
    a = p.parse_args()
    if a.cmd == "load":
        return run(todo_load)
    f, t = dt.date.fromisoformat(a.f), dt.date.fromisoformat(a.to)
    return run(lambda c, today, stores: [(s, d.isoformat()) for d in days(f, min(t, today - dt.timedelta(days=1))) for s in stores])


if __name__ == "__main__":
    sys.exit(main())
