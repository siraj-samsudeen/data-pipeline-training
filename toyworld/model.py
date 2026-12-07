"""Simulate the toy chain day by day and write everything that happened to truth.db.

truth.db is the world's private record. The POS API, the webhook pusher and the back-office
export each show a slice of it as of the world clock; the checks compare a trainee's warehouse
against it. Same seed, same world.
"""
import datetime as dt
import math
import random
import re
import sqlite3

from . import catalog as c

SCHEMA = """
create table store(short_code text, name text, plant_code text, region text, pos text, pos_ref text, opened_on text);
create table item(item_id integer primary key, sku text, name text, category_code text, stock_uom text, pack_kg real, tax_rate real);
create table category(category_code text, category text, department text, division text);
create table item_price(item_id integer, valid_from text, mrp real);
create table item_cost(item_id integer, valid_from text, cost real);
create table posb_item(code text, name text, sku text, sale_unit text, stock_units_per_sale_unit real, tax_rate real, in_crosswalk integer);
create table bill(pos text, store_ref text, bill_no text, version integer, published_on text, business_date text,
                  billed_at_utc text, status text, return_of text);
create table line(pos text, store_ref text, bill_no text, version integer, line_no integer, code text, qty real, unit_price real, tax_rate real);
create table payment(pos text, store_ref text, bill_no text, version integer, mode text, amount real);
create table po(po_no text, plant_code text, item_id integer, qty real, ordered_on text, cancelled_on text);
create table gr(gr_no text, po_no text, plant_code text, item_id integer, qty real, received_on text, posted_on text);
create table stock_count(plant_code text, item_id integer, counted_on text, qty real);
create table physical_eod(plant_code text, item_id integer, date text, qty real);
create table stockout(plant_code text, item_id integer, date text, unmet_qty real);
create table sale_units(plant_code text, item_id integer, date text, qty real);
"""


def _pack_kg(name):
    m = re.search(r"(\d+(?:\.\d+)?)(kg|g)\b", name)
    if not m:
        return None
    v = float(m.group(1))
    return v if m.group(2) == "kg" else v / 1000


def build(path, seed=7):
    rng = random.Random(seed)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    iso = dt.date.isoformat

    # ---- stores and categories ----
    db.executemany("insert into store values (?,?,?,?,?,?,?)",
                   [(s.short_code, s.name, s.plant_code, s.region, s.pos, s.pos_ref, iso(s.opened_on)) for s in c.STORES])
    db.executemany("insert into category values (?,?,?,?)", [(k[0], k[1], k[2], k[3]) for k in c.CATEGORIES])

    # ---- items, prices, costs ----
    items = []  # dicts
    iid = 0
    for code, _cat, _dep, _div, uom, tax, pop, names in c.CATEGORIES:
        lo, hi = c.PRICE_RANGE[code]
        for n in names:
            iid += 1
            items.append(dict(item_id=iid, sku=f"SKU-{iid:04d}", name=n, cat=code, uom=uom, tax=float(tax),
                              pack_kg=_pack_kg(n), pop=pop * rng.uniform(0.5, 1.5),
                              mrp=round(rng.uniform(lo, hi)), qty_avg=1.6 if uom == "pack" else 1.1))
    db.executemany("insert into item values (?,?,?,?,?,?,?)",
                   [(i["item_id"], i["sku"], i["name"], i["cat"], i["uom"], i["pack_kg"], i["tax"]) for i in items])
    price_hist, cost_hist = {}, {}
    for i in items:
        price_hist[i["item_id"]] = [(dt.date(2026, 1, 1), float(i["mrp"]))]
        cost_hist[i["item_id"]] = [(dt.date(2026, 1, 1), round(i["mrp"] * rng.uniform(0.72, 0.86), 2))]
    for when, share, up in [(dt.date(2026, 3, 15), 0.10, 1.05), (dt.date(2026, 4, 1), 0.08, 1.04)]:
        for i in rng.sample(items, int(len(items) * share)):
            price_hist[i["item_id"]].append((when, float(round(price_hist[i["item_id"]][-1][1] * up))))
    for when, share in [(dt.date(2026, 3, 1), 0.15), (dt.date(2026, 4, 5), 0.10)]:
        for i in rng.sample(items, int(len(items) * share)):
            cost_hist[i["item_id"]].append((when, round(cost_hist[i["item_id"]][-1][1] * rng.uniform(1.02, 1.08), 2)))
    db.executemany("insert into item_price values (?,?,?)", [(k, iso(d), p) for k, v in price_hist.items() for d, p in v])
    db.executemany("insert into item_cost values (?,?,?)", [(k, iso(d), p) for k, v in cost_hist.items() for d, p in v])

    def mrp(item_id, day):
        return [p for d, p in price_hist[item_id] if d <= day][-1]

    # ---- the South POS's own item list ----
    posb = []  # (code, name, sku|None, sale_unit, factor, tax, in_crosswalk, item|None, pop)
    loose = {"Basmati Rice 5kg", "Ponni Rice 5kg", "Matta Rice 5kg", "Toor Dal 1kg", "Chana Dal 1kg"}
    sellable = [i for i in items if i["cat"] != "SEA-FESTIVE"]
    chosen = rng.sample(sellable, 60)
    for n in loose:
        it = next(i for i in items if i["name"] == n)
        if it not in chosen:
            chosen.append(it)
    hidden = set(i["item_id"] for i in rng.sample([i for i in chosen if i["name"] not in loose], 2))
    for k, it in enumerate(chosen, 1):
        if it["name"] in loose:
            name = it["name"].upper().rsplit(" ", 1)[0] + " LOOSE"
            posb.append((f"B-{k:04d}", name, it["sku"], "kg", round(1 / it["pack_kg"], 4), it["tax"],
                         0 if it["item_id"] in hidden else 1, it, it["pop"]))
        else:
            unit = "kg" if it["uom"] == "kg" else "each"
            posb.append((f"B-{k:04d}", it["name"].upper(), it["sku"], unit, 1.0, it["tax"],
                         0 if it["item_id"] in hidden else 1, it, it["pop"]))
    for code, name, price, tax in c.POS_B_LOCAL_ONLY:
        posb.append((code, name, None, "each", 0.0, float(tax), 0, None, 1.5))
    db.executemany("insert into posb_item values (?,?,?,?,?,?,?)", [p[:7] for p in posb])
    local_price = {code: price for code, _n, price, _t in c.POS_B_LOCAL_ONLY}

    # ---- daily simulation ----
    total_pop = sum(i["pop"] for i in items)
    par = {}
    phys = {}
    disrupted = {(s.plant_code, i["item_id"]) for s in c.STORES for i in rng.sample(sellable, 2)}
    disrupt_window = (dt.date(2026, 3, 20), dt.date(2026, 3, 27))
    for s in c.STORES:
        for i in items:
            per_day = 70 * s.size * 2.9 * 1.1 * (i["pop"] / total_pop) * i["qty_avg"] * 1.15
            par[(s.plant_code, i["item_id"])] = max(2.0, per_day * 7)
    open_po = {}
    po_rows, gr_rows, count_rows, eod_rows, out_rows, unit_rows = [], [], [], [], [], []
    receipts = {}  # date -> list of (plant, item_id, qty)
    bills, lines, pays = [], [], []
    pending_returns = {}  # date -> list of (store, original bill dict)
    po_seq = gr_seq = 0
    seq_b = {s.pos_ref: 50000 for s in c.STORES if s.pos == "pos_b"}
    day_seq = {}

    def opening(s, day):
        for i in items:
            k = (s.plant_code, i["item_id"])
            q = par[k] * rng.uniform(0.7, 1.3)
            q = float(math.floor(q)) if i["uom"] == "pack" else round(q, 2)
            phys[k] = q
            count_rows.append((s.plant_code, i["item_id"], iso(day), q))

    def take(s, it, want, day):
        k = (s.plant_code, it["item_id"])
        have = phys[k]
        sold = want if have >= want else (math.floor(have) if it["uom"] == "pack" else round(max(0.0, have), 2))
        if sold < want - 1e-9:
            out_rows.append((s.plant_code, it["item_id"], iso(day), round(want - sold, 3)))
        phys[k] = round(have - sold, 4)
        return sold

    for s in c.STORES:
        opening(s, c.OPENING_COUNT if s.opened_on == c.START else s.opened_on - dt.timedelta(days=1))

    for day in c.days(c.START, c.END):
        for plant, item_id, q in receipts.pop(day, []):
            phys[(plant, item_id)] = round(phys[(plant, item_id)] + q, 4)
        wk = 1.3 if day.weekday() >= 5 else 1.0
        for s in c.STORES:
            if day < s.opened_on:
                continue
            n = round(70 * s.size * wk * rng.uniform(0.85, 1.15))
            minutes = sorted(rng.uniform(s.opens, s.closes) for _ in range(n))
            # returns due today happen at random times too
            todays_returns = pending_returns.pop((s.pos_ref, day), [])
            events = [(m, "sale", None) for m in minutes] + [(rng.uniform(s.opens, min(s.closes, 22 * 60)), "return", r) for r in todays_returns]
            events.sort(key=lambda e: e[0])
            for m, kind, ret in events:
                at = c.ist_to_utc(day, int(m * 60) / 60)
                bdate = day  # the trading day the till session opened on; the night store trades past midnight
                if bdate > c.END:
                    continue
                if s.pos == "pos_a":
                    key = (s.pos_ref, bdate)
                    day_seq[key] = day_seq.get(key, 0) + 1
                    bill_no = f"{s.pos_ref}-{bdate:%y%m%d}-{day_seq[key]:04d}"
                else:
                    seq_b[s.pos_ref] += 1
                    bill_no = str(seq_b[s.pos_ref])
                if kind == "return":
                    orig = ret
                    ln = rng.choice(orig["lines"])
                    it = ln["item"]
                    phys[(s.plant_code, it["item_id"])] += ln["qty"]
                    bl = [dict(code=ln["code"], qty=-ln["qty"], price=ln["price"], tax=ln["tax"], item=it)]
                    status, return_of = "paid", orig["bill_no"]
                else:
                    k = rng.choice([1, 1, 2, 2, 2, 3, 3, 4, 5, 6])
                    picked = []
                    pool = posb if s.pos == "pos_b" else items
                    weights = [p[8] if s.pos == "pos_b" else p["pop"] for p in pool]
                    while len(picked) < k:
                        p = rng.choices(pool, weights)[0]
                        if p not in picked:
                            picked.append(p)
                    status = "cancelled" if rng.random() < 0.02 else "paid"
                    bl = []
                    for p in picked:
                        if s.pos == "pos_a":
                            it, code = p, p["sku"]
                            want = float(rng.choice([1, 1, 1, 2, 2, 3])) if it["uom"] == "pack" else round(rng.uniform(0.25, 2.0), 2)
                            price, tax = mrp(it["item_id"], bdate), it["tax"]
                            stock_q = want
                        else:
                            code, _nm, sku, unit, factor, tax, _x, it, _pop = p
                            want = round(rng.uniform(0.25, 3.0), 2) if unit == "kg" else float(rng.choice([1, 1, 2, 3]))
                            if it is None:
                                price = local_price[code]
                            else:
                                base = mrp(it["item_id"], bdate)
                                price = round(base * factor * 1.05, 2) if factor != 1.0 else base
                            stock_q = round(want * factor, 4) if it is not None else 0
                        if it is not None and status == "paid":
                            got = take(s, it, stock_q, bdate)
                            if got < stock_q - 1e-9:
                                if got <= 0:
                                    continue
                                want = round(got / factor, 2) if s.pos == "pos_b" and factor not in (0, 1.0) else got
                                stock_q = got
                            unit_rows.append((s.plant_code, it["item_id"], iso(bdate), stock_q))
                        bl.append(dict(code=code, qty=want, price=price, tax=tax, item=it))
                    if not bl:
                        continue
                    return_of = None
                b = dict(pos=s.pos, store_ref=s.pos_ref, bill_no=bill_no, bdate=bdate, at=at, status=status,
                         return_of=return_of, lines=bl)
                bills.append(b)
                if kind == "sale" and status == "paid" and s.pos == "pos_a" and rng.random() < 0.01:
                    rd = bdate + dt.timedelta(days=rng.randint(1, 3))
                    pending_returns.setdefault((s.pos_ref, rd), []).append(b)
        # end of day: counts on Sunday, then replenishment
        for s in c.STORES:
            if day < s.opened_on:
                continue
            for it in items:
                k = (s.plant_code, it["item_id"])
                if day.weekday() == 6:
                    if rng.random() < 0.04 and phys[k] >= 1:
                        phys[k] = round(phys[k] - min(phys[k], rng.choice([1, 2])), 4)
                    count_rows.append((s.plant_code, it["item_id"], iso(day), phys[k]))
                if phys[k] < par[k] * 0.55 and k not in open_po:
                    q = par[k] * 1.1 - phys[k]
                    q = float(math.ceil(q)) if it["uom"] == "pack" else round(q, 1)
                    po_seq += 1
                    po_no = f"PO{po_seq:06d}"
                    if rng.random() < 0.03:
                        po_rows.append((po_no, s.plant_code, it["item_id"], q, iso(day), iso(day + dt.timedelta(days=1))))
                        continue
                    po_rows.append((po_no, s.plant_code, it["item_id"], q, iso(day), None))
                    lag = 7 if (k in disrupted and disrupt_window[0] <= day <= disrupt_window[1]) else 2
                    rec = day + dt.timedelta(days=lag)
                    post = rec + dt.timedelta(days=rng.randint(1, 3)) if rng.random() < 0.06 else rec
                    gr_seq += 1
                    gr_rows.append((f"GR{gr_seq:06d}", po_no, s.plant_code, it["item_id"], q, iso(rec), iso(post)))
                    receipts.setdefault(rec, []).append((s.plant_code, it["item_id"], q))
                    open_po[k] = rec
                if open_po.get(k) and open_po[k] <= day + dt.timedelta(days=1):
                    open_po.pop(k)
                eod_rows.append((s.plant_code, it["item_id"], iso(day), round(phys[k], 4)))

    # ---- write bills; then late corrections on the North POS ----
    for b in bills:
        _write_bill(b, 1, b["bdate"] + dt.timedelta(days=1), bills_out=bills_rows(db), rng=rng)
    north_days = sorted({(b["store_ref"], b["bdate"]) for b in bills if b["pos"] == "pos_a"})
    for store_ref, bdate in rng.sample(north_days, int(len(north_days) * 0.03)):
        cands = [b for b in bills if b["store_ref"] == store_ref and b["bdate"] == bdate and b["status"] == "paid" and not b["return_of"]]
        for b in rng.sample(cands, min(len(cands), rng.randint(1, 3))):
            ln = rng.choice(b["lines"])
            ln["price"] = round(ln["price"] * rng.choice([0.9, 0.92, 1.1]), 2)
            _write_bill(b, 2, bdate + dt.timedelta(days=rng.randint(2, 12)), bills_out=bills_rows(db), rng=rng)

    db.executemany("insert into po values (?,?,?,?,?,?)", po_rows)
    db.executemany("insert into gr values (?,?,?,?,?,?,?)", gr_rows)
    db.executemany("insert into stock_count values (?,?,?,?)", count_rows)
    db.executemany("insert into physical_eod values (?,?,?,?)", eod_rows)
    db.executemany("insert into stockout values (?,?,?,?)", out_rows)
    db.executemany("insert into sale_units values (?,?,?,?)", unit_rows)
    db.execute("create index bill_k on bill(pos, store_ref, business_date)")
    db.execute("create index bill_pub on bill(pos, version, published_on, store_ref, bill_no)")
    db.execute("create index line_k on line(store_ref, bill_no, version)")
    db.execute("create index pay_k on payment(store_ref, bill_no, version)")
    db.commit()
    db.close()


def bills_rows(db):
    return db


def _write_bill(b, version, published_on, bills_out, rng):
    db = bills_out
    db.execute("insert into bill values (?,?,?,?,?,?,?,?,?)",
               (b["pos"], b["store_ref"], b["bill_no"], version, published_on.isoformat(), b["bdate"].isoformat(),
                b["at"].isoformat().replace("+00:00", "Z"), b["status"], b["return_of"]))
    total = 0.0
    for n, ln in enumerate(b["lines"], 1):
        db.execute("insert into line values (?,?,?,?,?,?,?,?,?)",
                   (b["pos"], b["store_ref"], b["bill_no"], version, n, ln["code"], ln["qty"], ln["price"], ln["tax"]))
        total += ln["qty"] * ln["price"]
    total = round(total, 2)
    if "mode" not in b:
        r = rng.random()
        b["mode"] = "upi" if r < 0.5 else "cash" if r < 0.8 else "card"
        b["split"] = rng.random() < 0.05 and total > 0
        b["cash_share"] = rng.uniform(0.3, 0.7)
    if b["split"]:
        cash = round(total * b["cash_share"], 2)
        rows = [("cash", cash), ("upi", round(total - cash, 2))]
    else:
        rows = [("cash" if total < 0 else b["mode"], total)]
    db.executemany("insert into payment values (?,?,?,?,?,?)",
                   [(b["pos"], b["store_ref"], b["bill_no"], version, m, a) for m, a in rows])
