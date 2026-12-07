"""Phase B: sources of other shapes — a database, a push, hand-kept files."""
import datetime as dt
import sqlite3
import time

from checks.harness import Fail, state, truth

BO_KEYS = {
    "plants": ["plant_code"], "items": ["item_id"], "item_costs": ["item_id", "valid_from"],
    "goods_receipts": ["gr_no"], "stock_counts": ["plant_code", "item_id", "counted_on"],
}


def backoffice_rows(table):
    with sqlite3.connect(state.OUT / "backoffice.db") as b:
        cols = [r[1] for r in b.execute(f"pragma table_info({table})")]
        return cols, b.execute(f"select * from {table}").fetchall()


def norm(v):
    if v is None:
        return None
    try:
        return round(float(v), 4)
    except (TypeError, ValueError):
        return str(v)[:10] if len(str(v)) >= 10 and str(v)[4] == "-" else str(v)


def table_matches(w, table, where="", what=""):
    cols, rows = backoffice_rows(table)
    cols = [c for c in cols if c != "updated_at"]
    got = w.sql(f"select {', '.join(cols)} from bronze.backoffice_{table} {where}")
    want = {tuple(norm(v) for v in r[:len(cols)]) for r in rows}
    have = [tuple(norm(v) for v in r) for r in got]
    if len(have) != len(set(have)):
        raise Fail(f"{what}: bronze.backoffice_{table} has duplicate rows.")
    have = set(have)
    if want != have:
        miss, extra = want - have, have - want
        raise Fail(f"{what}: bronze.backoffice_{table} differs from the back office: {len(miss)} rows missing or "
                   f"stale (e.g. {next(iter(miss), None)}), {len(extra)} not in the back office (e.g. {next(iter(extra), None)}).")
    return len(want)


def b01(w):
    w.start("2026-02-10")
    w.must_succeed(w.run("load_backoffice"), "Copying the back office on 10-Feb")
    for t in BO_KEYS:
        table_matches(w, t, what="On 10-Feb")
    w.clock("2026-03-16")
    w.must_succeed(w.run("load_backoffice"), "Copying the back office on 16-Mar")
    n = {t: table_matches(w, t, what="On 16-Mar, after prices, costs and late postings changed") for t in BO_KEYS}
    return [f"bronze holds the back office tables as they stand: {n['goods_receipts']} goods receipts, "
            f"{n['item_costs']} cost rows, prices that changed on 15-Mar"]


def b02(w):
    w.start("2026-02-10")
    for d in range(10, 21):
        w.clock(f"2026-02-{d:02d}")
        w.must_succeed(w.run("load_backoffice"), f"The daily back office copy on {d}-Feb")
    table_matches(w, "purchase_orders", "where deleted_at is null", "Live purchase orders on 20-Feb")
    t = truth.db()
    gone = {r[0] for r in t.execute("select po_no from po where cancelled_on is not null and ordered_on>='2026-02-09' and cancelled_on<='2026-02-19'")}
    flagged = {r[0] for r in w.sql("select po_no from bronze.backoffice_purchase_orders where deleted_at is not null")}
    if not gone <= flagged:
        raise Fail(f"{len(gone - flagged)} purchase orders were deleted in the back office but bronze does not mark them "
                   f"(deleted_at), e.g. {sorted(gone - flagged)[:3]}. A deleted row must not stay 'live' in bronze.")
    return [f"{len(gone)} purchase orders cancelled (deleted) in the back office are kept in bronze with deleted_at set"]


def b03(w):
    w.start("2026-03-06")
    w.dial(duplicates=0.1)
    rec = w.start_bg("receive")
    try:
        w.wait_for_port(w.south_port, rec)
        msg = w.push_south()
        if "0 failed" not in msg:
            raise Fail(f"Some deliveries were refused or failed: {msg}")
        w.must_succeed(w.run("load_south"), "Loading landed South orders")
        w.must_succeed(w.run("load_south"), "Loading landed South orders a second time")
    finally:
        w.kill(rec)
    want = truth.south_orders("2026-03-06")
    got = {(str(r[0]), str(r[1])): r[2] for r in w.sql("select rest_id, order_id, status from bronze.south_orders")}
    n = w.sql("select count(*) from bronze.south_orders")[0][0]
    if n != len(got):
        raise Fail(f"bronze.south_orders has {n} rows for {len(got)} orders: duplicate deliveries were stored twice.")
    if set(got) != set(want):
        raise Fail(f"bronze.south_orders has {len(got)} orders; the South POS sent {len(want)} distinct orders "
                   f"({len(set(want) - set(got))} missing).")
    cancelled = sum(1 for k, v in want.items() if v == "cancelled")
    if sum(1 for v in got.values() if v == "Cancelled") != cancelled:
        raise Fail("The status of South orders in bronze does not match what was sent. Keep the source's status as sent.")
    return [f"{len(want)} South orders landed once each, though about 10% were delivered twice",
            "the receiver lands and answers; loading into bronze is a separate step"]


LESSONS = {"b01": b01, "b02": b02, "b03": b03}


def b06(w):
    from checks.lessons.a import bronze_matches
    w.start("2026-02-03")
    w.must_succeed(w.run("load"), "The load before anything changed")
    w.dial(shape="new_field"); w.clock("2026-02-05")
    w.must_succeed(w.run("load"), "The load after the POS added a field")
    bronze_matches(w, "2026-02-05", "After the POS added a field")
    w.dial(shape="string_numbers"); w.clock("2026-02-07")
    w.must_succeed(w.run("load"), "The load after the POS started sending numbers as text")
    bronze_matches(w, "2026-02-07", "After the POS sent numbers as text")
    w.dial(shape="renamed"); w.clock("2026-02-09")
    p = w.run("load")
    nulls = w.sql("select count(*) from bronze.pos_bill_lines where unit_price is null or qty is null")[0][0]
    if nulls:
        raise Fail(f"After the POS renamed unit_price to rate, bronze got {nulls} lines with no price. "
                   "A field you rely on disappearing must stop the load for that day, not load blanks.")
    if p.returncode == 0:
        bronze_matches(w, "2026-02-09", "The load said it succeeded after the POS renamed a field")
    w.dial(shape=""); w.must_succeed(w.run("load"), "The load after the POS went back to its old shape")
    bronze_matches(w, "2026-02-09", "After the POS went back to its old shape")
    return ["a new field changed nothing, numbers sent as text were read as numbers",
            "a renamed field stopped the load loudly instead of loading blanks, and the next run caught up"]


def b07(w):
    import re
    from checks.harness import api
    w.start("2026-02-03")
    w.dial(shape="new_field")
    w.must_succeed(w.run("load"), "The load with customer phone numbers in the bills")
    numbers = {re.sub(r"\D", "", api.phone_for(b))[-10:] for (b,) in w.sql("select bill_no from bronze.pos_bills") if api.phone_for(b)}
    for schema, table, col, kind in w.sql("""select table_schema, table_name, column_name, data_type from information_schema.columns
                                            where table_schema not in ('information_schema', 'pg_catalog')"""):
        if kind not in ("VARCHAR", "JSON"):
            continue
        for (v,) in w.sql(f'select "{col}" from "{schema}"."{table}" where regexp_matches(cast("{col}" as varchar), \'9[0-9 -]{{9,}}\') limit 5000'):
            digits = re.sub(r"\D", "", str(v))
            if any(n in digits for n in numbers):
                raise Fail(f"{schema}.{table}.{col} holds a customer's phone number. Personal data must not be stored; keep a key instead.")
    rows = w.sql("select bill_no, customer_key from bronze.pos_bills")
    keys = {}
    for bill_no, key in rows:
        ph = api.phone_for(bill_no)
        if (ph is None) != (key is None):
            raise Fail(f"Bill {bill_no}: customer_key should be {'empty' if ph is None else 'set'}: the bill "
                       f"{'has no' if ph is None else 'has a'} customer phone.")
        if ph:
            keys.setdefault(ph, set()).add(key)
    if any(len(v) > 1 for v in keys.values()):
        raise Fail("The same phone number got different customer_keys. The key must be the same every time, so repeat visits can be counted.")
    if len({k for v in keys.values() for k in v}) != len(keys):
        raise Fail("Different phone numbers got the same customer_key.")
    return [f"no phone number is stored anywhere; {len(keys)} customers have a stable customer_key instead"]


LESSONS.update({"b06": b06, "b07": b07})
