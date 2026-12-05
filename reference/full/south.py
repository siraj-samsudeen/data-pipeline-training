"""Reference: the South POS pushes orders to us (mentors only).

  python south.py receive     a webhook receiver; it only lands each delivery in a file and answers 200
  python south.py load        moves landed orders into bronze, once each
The receiver never opens the warehouse: DuckDB allows one writer, and a receiver that held it would
block every other load.
"""
import datetime as dt
import glob
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import duckdb

LANDING = os.environ["LANDING_DIR"]
_lock = threading.Lock()


class Receiver(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            order = json.loads(body)
            order["restID"], order["order"]["orderID"]
        except (ValueError, KeyError, TypeError):
            self.send_response(400); self.end_headers(); return
        os.makedirs(LANDING, exist_ok=True)
        path = os.path.join(LANDING, f"south-{dt.date.today():%Y%m%d}.jsonl")
        with _lock, open(path, "a") as f:  # land first, answer second: a 200 means it is on disk
            f.write(json.dumps({"received_at": dt.datetime.now(dt.timezone.utc).isoformat(), "payload": order}) + "\n")
            f.flush(); os.fsync(f.fileno())
        self.send_response(200); self.end_headers()


def receive():
    port = int(os.environ.get("SOUTH_PORT", "8800"))
    print(f"receiving South POS orders on :{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Receiver).serve_forever()


def load():
    w = duckdb.connect(os.environ["WAREHOUSE_PATH"])
    w.execute("""create schema if not exists bronze;
    create table if not exists bronze.south_orders(rest_id varchar, order_id varchar, created_on timestamp, status varchar,
        payment_type varchar, total double, items json, received_at timestamptz, primary key(rest_id, order_id));""")
    n = 0
    for path in sorted(glob.glob(os.path.join(LANDING, "*.jsonl"))):
        rows = []
        for line in open(path):
            r = json.loads(line); p = r["payload"]; o = p["order"]
            rows.append([p["restID"], str(o["orderID"]), o["created_on"], o["status"], o["payment_type"], o["total"],
                         json.dumps(p["order_items"]), r["received_at"]])
        w.executemany("insert or replace into bronze.south_orders values (?,?,?,?,?,?,?,?)", rows)
        n += len(rows)
    print(f"{n} deliveries read; {w.execute('select count(*) from bronze.south_orders').fetchone()[0]} distinct orders in bronze")
    return 0


if __name__ == "__main__":
    sys.exit(receive() if sys.argv[1] == "receive" else load())
