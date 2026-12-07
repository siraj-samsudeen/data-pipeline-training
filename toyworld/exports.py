"""What the business hands you, as of the world clock: the back office database, the ops CSV
files, and the South POS webhook deliveries."""
import csv
import datetime as dt
import json
import os
import random
import sqlite3
import time
import urllib.error
import urllib.request

from . import catalog as c
from . import state


def write_backoffice(clock: dt.date) -> None:
    """Rebuild out/backoffice.db: the back office as it stands at the start of `clock`."""
    upto = (clock - dt.timedelta(days=1)).isoformat()
    t = sqlite3.connect(state.TRUTH)
    state.OUT.mkdir(parents=True, exist_ok=True)
    tmp = state.OUT / "backoffice.db.tmp"
    tmp.unlink(missing_ok=True)
    b = sqlite3.connect(tmp)
    b.executescript("""
    create table plants(plant_code text primary key, plant_name text, opened_on text);
    create table items(item_id integer primary key, sku text, item_name text, category_code text, stock_uom text,
                       pack_kg real, mrp real, tax_rate real, updated_at text);
    create table item_costs(item_id integer, valid_from text, cost real, updated_at text, primary key(item_id, valid_from));
    create table purchase_orders(po_no text primary key, plant_code text, item_id integer, qty real, ordered_on text, updated_at text);
    create table goods_receipts(gr_no text primary key, po_no text, plant_code text, item_id integer, qty real,
                                received_on text, posted_on text, updated_at text);
    create table stock_counts(plant_code text, item_id integer, counted_on text, qty real, updated_at text,
                              primary key(plant_code, item_id, counted_on));
    """)
    ts = lambda d: f"{d}T12:30:00Z"
    b.executemany("insert into plants values (?,?,?)",
                  [(s.plant_code, s.name.upper() + " STORE", s.opened_on.isoformat()) for s in c.STORES if s.opened_on.isoformat() <= upto])
    items = t.execute("select item_id, sku, name, category_code, stock_uom, pack_kg, tax_rate from item").fetchall()
    for it in items:
        p = t.execute("select valid_from, mrp from item_price where item_id=? and valid_from<=? order by valid_from desc limit 1",
                      (it[0], upto)).fetchone()
        it, changed = list(it), p[0]
        moved = c.RECATEGORISED.get(it[2])
        if moved and upto >= moved[1]:  # merchandising moved the item to another category; the row changes in place
            it[3], changed = moved[0], max(changed, moved[1])
        b.execute("insert into items values (?,?,?,?,?,?,?,?,?)", (*it[:6], p[1], it[6], ts(changed)))
    b.executemany("insert into item_costs values (?,?,?,?)",
                  [(r[0], r[1], r[2], ts(r[1])) for r in t.execute("select * from item_cost where valid_from<=?", (upto,))])
    # a purchase order cancelled in the back office is deleted, not flagged
    b.executemany("insert into purchase_orders values (?,?,?,?,?,?)",
                  [(*r, ts(r[4])) for r in t.execute(
                      "select po_no, plant_code, item_id, qty, ordered_on from po where ordered_on<=? and (cancelled_on is null or cancelled_on>?)",
                      (upto, upto))])
    b.executemany("insert into goods_receipts values (?,?,?,?,?,?,?,?)",
                  [(*r, ts(r[6])) for r in t.execute("select * from gr where posted_on<=?", (upto,))])
    b.executemany("insert into stock_counts values (?,?,?,?,?)",
                  [(*r, ts(r[2])) for r in t.execute("select * from stock_count where counted_on<=?", (upto,))])
    b.commit()
    b.close()
    os.replace(tmp, state.OUT / "backoffice.db")


def write_csvs(seed: int) -> None:
    """The files the business keeps by hand. They do not change with the clock."""
    t = sqlite3.connect(state.TRUTH)
    state.OUT.mkdir(parents=True, exist_ok=True)
    with open(state.OUT / "stores.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["short_code", "store_name", "region", "plant_code", "pos_system", "pos_store_ref", "opened_on"])
        for s in c.STORES:
            w.writerow([s.short_code, s.name, s.region, s.plant_code, "Shop POS" if s.pos == "pos_a" else "South POS",
                        s.pos_ref, s.opened_on.isoformat()])
    with open(state.OUT / "merchandise_hierarchy.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["category_code", "category", "department", "division"])
        for r in t.execute("select * from category where department is not null"):
            w.writerow(r)
    with open(state.OUT / "south_item_crosswalk.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["south_item_code", "south_item_name", "sku", "sale_unit", "stock_units_per_sale_unit"])
        for r in t.execute("select code, name, sku, sale_unit, stock_units_per_sale_unit from posb_item where in_crosswalk=1 order by code"):
            w.writerow(r)
    # monthly sales targets, keyed the way the business writes them: by store name, one of them misspelt
    rng = random.Random(seed + 1)
    names = {s.pos_ref: s.name for s in c.STORES}
    names["S04"] = "Devi Nite Mart"
    with open(state.OUT / "sales_targets.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["month", "store_name", "target_sales_ex_tax"])
        for month in ["2026-02", "2026-03", "2026-04"]:
            for s in c.STORES:
                if s.opened_on.isoformat()[:7] > month:
                    continue
                amt = t.execute("""select sum(l.qty*l.unit_price/(1+l.tax_rate/100.0)) from line l join bill b
                                   on b.store_ref=l.store_ref and b.bill_no=l.bill_no and b.version=l.version
                                   where b.store_ref=? and substr(b.business_date,1,7)=? and b.status='paid' and b.version=1""",
                                (s.pos_ref, month)).fetchone()[0] or 0
                w.writerow([month, names[s.pos_ref], int(round(amt * rng.uniform(0.95, 1.12), -3))])


def south_orders(day: dt.date):
    t = sqlite3.connect(state.TRUTH)
    t.row_factory = sqlite3.Row
    for b in t.execute("select * from bill where pos='pos_b' and business_date=? order by billed_at_utc", (day.isoformat(),)).fetchall():
        local = dt.datetime.fromisoformat(b["billed_at_utc"].replace("Z", "+00:00")).astimezone(c.IST)
        lines = t.execute("select code, qty, unit_price, tax_rate from line where store_ref=? and bill_no=? order by line_no",
                          (b["store_ref"], b["bill_no"])).fetchall()
        names = dict(t.execute("select code, name from posb_item").fetchall())
        pays = t.execute("select mode from payment where store_ref=? and bill_no=?", (b["store_ref"], b["bill_no"])).fetchall()
        mode = "Part Payment" if len(pays) > 1 else {"upi": "UPI", "cash": "Cash", "card": "Card"}[pays[0][0]]
        total = round(sum(l[1] * l[2] for l in lines), 2)
        yield {"restID": b["store_ref"],
               "order": {"orderID": b["bill_no"], "created_on": local.strftime("%Y-%m-%d %H:%M:%S"),
                         "status": "Success" if b["status"] == "paid" else "Cancelled",
                         "payment_type": mode, "total": total},
               "order_items": [{"itemcode": l[0], "name": names[l[0]], "quantity": l[1], "price": l[2], "tax_percent": l[3]} for l in lines]}


def push_south(s: dict, upto: dt.date) -> str:
    """Deliver South POS orders for every closed day not yet delivered, like a webhook would."""
    url = s.get("pos_b_url")
    if not url:
        return "South POS: no webhook URL set (world south-url <url>); nothing sent."
    start = dt.date.fromisoformat(s["pos_b_pushed_until"]) + dt.timedelta(days=1) if s.get("pos_b_pushed_until") else c.POS_B_START
    sent = failed = 0
    dup = s["dials"]["duplicates"]
    rng = random.Random()
    day = start
    while day < upto:
        for order in south_orders(day):
            for _ in range(2 if rng.random() < dup else 1):
                ok = False
                for attempt in range(3):
                    try:
                        req = urllib.request.Request(url, data=json.dumps(order).encode(), method="POST",
                                                     headers={"Content-Type": "application/json"})
                        with urllib.request.urlopen(req, timeout=10) as r:
                            ok = 200 <= r.status < 300
                    except (urllib.error.URLError, OSError):
                        ok = False
                    if ok:
                        break
                    time.sleep(1)
                sent += ok
                failed += not ok
        s["pos_b_pushed_until"] = day.isoformat()
        day += dt.timedelta(days=1)
    state.save(s)
    return f"South POS: delivered {sent} orders, {failed} failed after 3 tries, up to {s.get('pos_b_pushed_until') or '-'}."
