"""The Shop POS: a small HTTP API the North stores' tills report to.

GET /today                         the shop's date (the world clock)
GET /stores                        the stores on this POS
GET /bills?store=S01&date=YYYY-MM-DD&page=1
                                   bills of one store for one closed day, 50 per page
GET /changes?since=YYYY-MM-DD      store-days whose bills were corrected after `since`
GET /loyalty/transactions?cursor=&limit=200
                                   loyalty points earned on North bills, oldest first. Pass a
                                   page's `next_cursor` to get what comes after it; keep the last
                                   one to carry on next time. `has_more` false means you are up to date.

Every call needs the header  X-Api-Key: <key from the lesson>.
"""
import base64
import collections
import datetime as dt
import zlib
import json
import random
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import catalog as c
from . import state

PAGE = 50
_calls = collections.deque()
_lock = threading.RLock()


def _log(entry):
    with _lock, open(state.REQUEST_LOG, "a") as f:
        f.write(json.dumps(entry) + "\n")


def phone_for(bill_no):
    """A made-up Indian mobile number for the customer on a bill, or None (about 4 in 10 bills have none)."""
    h = zlib.crc32(("phone" + bill_no).encode())
    return None if h % 10 < 4 else f"+91 9{h % 1000000000:09d}"


def _shape(bill, shape):
    """The `shape` dial: the source changes the shape of what it sends, without warning."""
    if shape == "new_field":
        bill["customer_phone"] = phone_for(bill["bill_no"])
    elif shape == "renamed":
        for l in bill["lines"]:
            l["rate"] = l.pop("unit_price")
    elif shape == "string_numbers":
        for l in bill["lines"]:
            l["qty"], l["unit_price"] = f"{l['qty']:.3f}", f"{l['unit_price']:.2f}"
    return bill


def member_for(bill_no):
    """About 4 in 10 bills belong to a loyalty member."""
    h = zlib.crc32(("member" + bill_no).encode())
    return None if h % 10 >= 4 else f"M{h % 600:04d}"


def loyalty_rows(db, clock, after=("", "", ""), limit=None):
    """Loyalty transactions visible at `clock`, ordered by (published_on, store, bill_no), after a position."""
    rows = db.execute("""select b.published_on, b.store_ref, b.bill_no, b.billed_at_utc, sum(l.qty*l.unit_price) total
                         from bill b join line l on l.store_ref=b.store_ref and l.bill_no=b.bill_no and l.version=b.version
                         where b.pos='pos_a' and b.version=1 and b.status='paid' and b.return_of is null and b.published_on<=?
                           and (b.published_on, b.store_ref, b.bill_no) > (?, ?, ?)
                         group by 1,2,3,4 order by 1,2,3""", (clock, *after)).fetchall()
    out = []
    for r in rows:
        m = member_for(r[2])
        if m is None or int(r[4] // 100) == 0:
            continue
        out.append({"txn_id": f"LT-{r[2]}", "member_id": m, "store_id": r[1], "bill_no": r[2], "earned_at": r[3],
                    "points": int(r[4] // 100), "_pos": (r[0], r[1], r[2])})
        if limit and len(out) >= limit:
            break
    return out


def _visible_bills(db, store, day, clock):
    rows = db.execute(
        """select b.* from bill b
           join (select store_ref, bill_no, max(version) v from bill
                 where pos='pos_a' and store_ref=? and business_date=? and published_on<=? group by 1,2) m
             on b.store_ref=m.store_ref and b.bill_no=m.bill_no and b.version=m.v
           order by b.billed_at_utc, b.bill_no""", (store, day, clock)).fetchall()
    out = []
    for r in rows:
        lines = db.execute("select line_no,code,qty,unit_price,tax_rate from line where store_ref=? and bill_no=? and version=? order by line_no",
                           (r["store_ref"], r["bill_no"], r["version"])).fetchall()
        pays = db.execute("select mode,amount from payment where store_ref=? and bill_no=? and version=?",
                          (r["store_ref"], r["bill_no"], r["version"])).fetchall()
        out.append({
            "bill_no": r["bill_no"], "store_id": r["store_ref"], "billed_at": r["billed_at_utc"],
            "status": r["status"], "return_of": r["return_of"], "version": r["version"],
            "updated_at": r["published_on"] + "T00:30:00Z",
            "lines": [{"line_no": l[0], "item_code": l[1], "qty": l[2], "unit_price": l[3], "tax_rate": l[4]} for l in lines],
            "payments": [{"mode": p[0], "amount": p[1]} for p in pays],
        })
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "ShopPOS/1.0"

    def log_message(self, *a):  # quiet console; we keep our own log
        pass

    def _send(self, code, body, headers=None):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):  # the caller was killed mid-request
            pass
        u = urlparse(self.path)
        _log({"at": time.time(), "path": u.path, "query": {k: v[0] for k, v in parse_qs(u.query).items()}, "status": code})

    def do_GET(self):
        s = state.load()
        d = s["dials"]
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if self.headers.get("X-Api-Key") != c.POS_A_KEY:
            return self._send(401, {"error": "missing or wrong X-Api-Key"})
        if d["rate_limit"]:
            now = time.time()
            with _lock:
                while _calls and now - _calls[0] > 10:
                    _calls.popleft()
                if len(_calls) >= d["rate_limit"]:
                    return self._send(429, {"error": "too many requests, slow down"}, {"Retry-After": "2"})
                _calls.append(now)
        if d["slow_ms"]:
            time.sleep(d["slow_ms"] / 1000)
        if d["flaky"] and random.random() < d["flaky"]:
            return self._send(500, {"error": "internal error, try again"})
        clock = s["clock"]
        if u.path == "/today":
            return self._send(200, {"today": clock})
        if u.path == "/stores":
            return self._send(200, {"stores": [{"store_id": x.pos_ref, "name": x.name.upper()} for x in c.STORES if x.pos == "pos_a"]})
        db = sqlite3.connect(state.TRUTH)
        db.row_factory = sqlite3.Row
        try:
            if u.path == "/bills":
                store, day = q.get("store"), q.get("date")
                if store not in {x.pos_ref for x in c.STORES if x.pos == "pos_a"}:
                    return self._send(404, {"error": f"unknown store {store!r}"})
                try:
                    dt.date.fromisoformat(day or "")
                except ValueError:
                    return self._send(400, {"error": "date must be YYYY-MM-DD"})
                if day >= clock:
                    return self._send(409, {"error": f"{day} is not closed yet; the latest closed day is the one before {clock}"})
                if f"{store}:{day}" in d["outages"]:
                    return self._send(500, {"error": "store server unreachable"})
                bills = [_shape(b, d["shape"]) for b in _visible_bills(db, store, day, clock)]
                pages = max(1, -(-len(bills) // PAGE))
                page = int(q.get("page", 1))
                if page < 1 or page > pages:
                    return self._send(400, {"error": f"page must be 1..{pages}"})
                return self._send(200, {"store_id": store, "date": day, "page": page, "pages": pages,
                                        "bills": bills[(page - 1) * PAGE: page * PAGE]})
            if u.path == "/changes":
                since = q.get("since", "1900-01-01")
                rows = db.execute("""select distinct store_ref, business_date, published_on from bill
                                     where pos='pos_a' and version>1 and published_on>? and published_on<=?
                                     order by published_on, store_ref, business_date""", (since, clock)).fetchall()
                return self._send(200, {"changes": [{"store_id": r[0], "date": r[1], "changed_on": r[2]} for r in rows]})
            if u.path == "/loyalty/transactions":
                limit = min(int(q.get("limit", 200)), 200)
                after = ("", "", "")
                if q.get("cursor"):
                    try:
                        after = tuple(base64.urlsafe_b64decode(q["cursor"].encode()).decode().split("|"))
                        assert len(after) == 3
                    except Exception:
                        return self._send(400, {"error": "bad cursor; use the next_cursor of a page exactly as given"})
                rows = loyalty_rows(db, clock, after, limit)
                nxt = base64.urlsafe_b64encode("|".join(rows[-1]["_pos"]).encode()).decode() if rows else q.get("cursor")
                for r in rows:
                    r.pop("_pos")
                return self._send(200, {"transactions": rows, "next_cursor": nxt, "has_more": len(rows) == limit})
            return self._send(404, {"error": "no such endpoint"})
        finally:
            db.close()


def serve(port=8700, host="127.0.0.1"):
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"Shop POS listening on http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
