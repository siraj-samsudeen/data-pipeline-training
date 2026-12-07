"""Phases C-E: silver per source, conformed across sources, gold. Each check runs every load, then `build`."""
import datetime as dt

from checks.harness import Fail, truth

NORTH = ["1001", "1002", "1003", "1004"]
ALL = NORTH + ["2001", "2002"]


def everything(w, clock, south=True):
    w.clock(clock)
    w.must_succeed(w.run("load", timeout=600), f"The POS load on {clock}")
    w.must_succeed(w.run("load_backoffice"), f"The back office copy on {clock}")
    if True:  # every slot runs every load, even before the South chain exists
        rec = w.start_bg("receive")
        try:
            w.wait_for_port(w.south_port, rec)
            w.push_south()
            w.must_succeed(w.run("load_south"), "Loading South orders")
        finally:
            w.kill(rec)
    w.must_succeed(w.run("build", timeout=600), f"The silver and gold build on {clock}")


def close(a, b, tol=0.05):
    return abs((a or 0) - (b or 0)) <= tol


def per_store_day(w, sql):
    return {(str(r[0]), str(r[1])): r[2] for r in w.sql(sql)}


def compare(want, got, what, tol=0.05):
    bad = sorted(k for k in set(want) | set(got) if not close(want.get(k), got.get(k), tol))
    if bad:
        k = bad[0]
        raise Fail(f"{what}: {len(bad)} differ. First: {k}: expected {want.get(k)}, found {got.get(k)}.")


def c01(w):
    w.start("2026-02-15")
    everything(w, "2026-02-15", south=False)
    want = {(s, d): v for (s, d), v in truth.net_sales_ex_tax("2026-02-01", "2026-02-14", "2026-02-15").items()}
    got = per_store_day(w, """select st.store_code, cast(n.business_date as varchar), sum(n.net_sales_ex_tax)
                               from silver.north_sales n join (select '1001' store_code, 'S01' r union all select '1002','S02'
                               union all select '1003','S03' union all select '1004','S04') st on st.r=n.store_id group by all""")
    off = sorted(k for k in want if not close(want[k], got.get(k), 0.5))
    if off and all(k[0] == "1004" for k in off):
        raise Fail("Every North store matches except the night store (S04). Its bills after midnight belong to the "
                   "trading day they started in. Where does your business_date come from?")
    compare({k: round(v, 2) for k, v in want.items()}, got, "Net sales ex tax per store-day in silver.north_sales", 0.5)
    return ["silver.north_sales: paid bills only, latest version, returns subtract, tax taken out",
            "the night store's after-midnight bills stay on their trading day"]


def c02(w):
    w.start("2026-03-11")
    w.dial(duplicates=0.1)
    everything(w, "2026-03-11")
    want = {k: round(v, 2) for k, v in truth.net_sales_ex_tax("2026-03-01", "2026-03-10").items() if k[0] in ("2001", "2002")}
    got = per_store_day(w, """select case rest_id when '770101' then '2001' else '2002' end, cast(business_date as varchar),
                               sum(net_sales_ex_tax) from silver.south_sales group by all""")
    compare(want, got, "Net sales ex tax per store-day in silver.south_sales", 0.5)
    return ["silver.south_sales: duplicates gone, cancelled orders out, tax taken out of tax-inclusive prices"]


def d01(w):
    w.start("2026-02-03"); everything(w, "2026-02-03", south=False)
    rows = w.sql("select store_code, short_code, region, pos_store_ref from silver_cross.stores order by 1")
    want = [("1001", "KAR", "North", "S01"), ("1002", "BEL", "North", "S02"), ("1003", "CHA", "North", "S03"),
            ("1004", "DEV", "North", "S04"), ("2001", "MAR", "South", "770101"), ("2002", "SIL", "South", "770102")]
    if [tuple(map(str, r)) for r in rows] != want:
        raise Fail(f"silver_cross.stores should have one row per store keyed by store_code (the back office plant code). Found {rows}")
    return ["one store table joins both POS systems' store references to the back office plant code"]


def d02(w):
    w.start("2026-03-21"); everything(w, "2026-03-21")
    got = {r[0] for r in w.sql("select south_item_code from silver_cross.unmatched_south_items")}
    want = truth.south_unmatched_codes()
    if got != want:
        raise Fail(f"unmatched_south_items should list exactly the South codes the crosswalk misses: expected {sorted(want)}, found {sorted(got)}.")
    return [f"the {len(want)} South items with no crosswalk row are listed for merchandising to fix"]


def d03(w):
    w.start("2026-02-03"); everything(w, "2026-02-03", south=False)
    rows = w.sql("select category_code, department, division, count(*) from silver_cross.items group by all")
    fest = [r for r in rows if r[0] == "SEA-FESTIVE"]
    if not fest:
        raise Fail("Festive items (category SEA-FESTIVE) are missing from silver_cross.items. Items whose category is not in the hierarchy must not disappear.")
    if fest[0][1] != "Unmapped" or fest[0][2] != "Unmapped":
        raise Fail(f"Festive items should have department and division 'Unmapped'; found {fest[0][1]!r}, {fest[0][2]!r}.")
    n = sum(r[3] for r in rows)
    if n != 86:
        raise Fail(f"silver_cross.items has {n} items; the back office has 86.")
    return ["every item is in silver_cross.items; the festive ones the hierarchy lacks sit in 'Unmapped'"]


def d04(w):
    w.start("2026-02-03"); everything(w, "2026-02-03", south=False)
    rows = {str(r[0]): (r[1], r[2], r[3]) for r in w.sql(
        "select date, fiscal_year, fiscal_month_no, month_label from silver_cross.calendar where date in ('2026-03-31','2026-04-01','2027-01-15')")}
    want = {"2026-03-31": ("FY26", 12, "Mar'26"), "2026-04-01": ("FY27", 1, "Apr'26"), "2027-01-15": ("FY27", 10, "Jan'27")}
    if rows != want:
        raise Fail(f"silver_cross.calendar: expected {want}, found {rows}. The financial year starts on 1 April and is named by the year it ends in.")
    return ["the calendar knows the April financial year: 1-Apr-2026 is month 1 of FY27"]


def d05(w):
    w.start("2026-03-11"); everything(w, "2026-03-11")
    dup = w.sql("select store_code, business_date, sku, count(*) from gold.sales_daily group by all having count(*)>1 limit 3")
    if dup:
        raise Fail(f"gold.sales_daily has more than one row per store, day and sku: {dup}")
    want = {k: round(v, 2) for k, v in truth.net_sales_ex_tax("2026-02-01", "2026-03-10", "2026-03-11").items()}
    got = per_store_day(w, "select store_code, cast(business_date as varchar), sum(net_sales_ex_tax) from gold.sales_daily group by all")
    compare(want, got, "Net sales per store-day in gold.sales_daily (both POS systems)", 0.5)
    q = {(r[0], str(r[1]), r[2]): r[3] for r in w.sql("select store_code, business_date, sku, qty_stock_units from gold.sales_daily where store_code like '10%'")}
    tq = truth.north_qty("2026-03-11")
    bad = [k for k in tq if not close(tq[k], q.get(k), 0.001)]
    if bad:
        raise Fail(f"qty_stock_units differs for {len(bad)} North store-day-items, e.g. {bad[0]}: expected {tq[bad[0]]}, found {q.get(bad[0])}.")
    return ["gold.sales_daily: one row per store, day and sku across both POS systems, every rupee kept, "
            "including South items the crosswalk does not know"]


def e01(w):
    w.start("2026-05-01")
    everything(w, "2026-05-01")
    rows = {(r[0], r[1]): (r[2], r[3]) for r in w.sql("select month, store_code, net_sales_ex_tax, target from gold.sales_vs_target")}
    if ("2026-02", "1004") not in rows:
        raise Fail("Devi Night Mart has no target row for Feb. The targets file spells it 'Devi Nite Mart'.")
    if len(rows) != 16:
        raise Fail(f"gold.sales_vs_target should have 16 store-months (4 North stores x 3 months, 2 South x 2); found {len(rows)}.")
    sales = truth.net_sales_ex_tax("2026-02-01", "2026-04-30", "2026-05-01")
    for (m, s), (net, _t) in rows.items():
        want = sum(v for (st, d), v in sales.items() if st == s and d.startswith(m))
        if not close(want, net, 1):
            raise Fail(f"Sales for {s} in {m} are {net}; expected {round(want, 2)}.")
    return ["every store-month has its target, the misspelt store name included"]


def e02(w):
    w.start("2026-03-21"); everything(w, "2026-03-21")
    want = truth.stock_eod(NORTH, "2026-02-01", "2026-03-16")  # days whose receipts have all been posted by now
    got = {(r[0], r[1], str(r[2])): r[3] for r in w.sql(
        "select store_code, sku, date, qty_on_hand from gold.stock_on_hand where store_code like '10%' and date between '2026-02-01' and '2026-03-16'")}
    bad = [k for k in want if not close(want[k], got.get(k), 0.01)]
    if bad:
        k = bad[0]
        raise Fail(f"Stock on hand differs for {len(bad)} of {len(want)} North store-item-days. First: {k}: expected {want[k]}, found {got.get(k)}. "
                   "Start from the latest count, then add receipts and take away sales after it.")
    neg = w.sql("select count(*) from gold.stock_on_hand where store_code like '10%' and qty_on_hand < -0.001 and date <= '2026-03-16'")[0][0]
    if neg:
        raise Fail(f"{neg} store-item-days have negative stock. Physical stock cannot go below zero: are receipts dated by posted_on?")
    return [f"stock on hand matches the shelves for {len(want)} North store-item-days, with late postings dated when the goods arrived"]


def e03(w):
    w.start("2026-04-01"); everything(w, "2026-04-01")
    eod = truth.stock_eod(NORTH, "2026-02-01", "2026-03-27")
    want = {}
    for (s, _sku, d), q in eod.items():
        want[(s, d)] = want.get((s, d), 0) + (1 if round(q, 3) <= 0 else 0)
    got = per_store_day(w, "select store_code, cast(date as varchar), items_out_of_stock from gold.availability_daily where store_code like '10%' and date between '2026-02-01' and '2026-03-27'")
    compare(want, got, "Items out of stock per store-day", 0)
    worst = max(want.items(), key=lambda kv: kv[1])
    return [f"out-of-stock counts match for every North store-day; the worst was {worst[0][0]} on {worst[0][1]} with {worst[1]} items"]


def e04(w):
    w.start("2026-04-16"); everything(w, "2026-04-16")
    want = {k: v for k, v in truth.north_cost_of_sales("2026-04-16").items() if k[0] < "2026-04"}
    got = {(r[0], r[1]): r[2] for r in w.sql("select month, store_code, cost_of_sales from gold.margin_monthly where store_code like '10%' and month < '2026-04'")}
    bad = [k for k in want if not close(want[k], got.get(k), 1)]
    if bad:
        raise Fail(f"Cost of sales differs for {len(bad)} store-months, e.g. {bad[0]}: expected {round(want[bad[0]], 2)}, found {got.get(bad[0])}. "
                   "Use the cost valid on the day of the sale (costs changed on 1-Mar).")
    return ["cost of sales uses the cost on the day of each sale, so February margins did not move when March costs arrived"]


def e05(w):
    w.start("2026-02-02")
    first, second = truth.correction_window()
    everything(w, first, south=False)
    everything(w, second, south=False)
    last = (dt.date.fromisoformat(second) - dt.timedelta(days=1)).isoformat()
    want = {k: round(v, 2) for k, v in truth.net_sales_ex_tax("2026-02-01", last, second).items()}
    got = per_store_day(w, "select store_code, cast(business_date as varchar), sum(net_sales_ex_tax) from gold.sales_daily group by all")
    compare(want, got, "After corrections to old days arrived, net sales per store-day in gold", 0.5)
    return ["corrections the POS published days later reach gold, however old the day they correct"]


LESSONS = {"c01": c01, "c02": c02, "d01": d01, "d02": d02, "d03": d03, "d04": d04, "d05": d05,
           "e01": e01, "e02": e02, "e03": e03, "e04": e04, "e05": e05}
