"""What really happened, for the checker. Trainees never read this."""
import datetime as dt
import sqlite3

from . import state


def db():
    t = sqlite3.connect(state.TRUTH)
    t.row_factory = sqlite3.Row
    return t


def closed_days(start: dt.date, clock: dt.date):
    d = start
    while d < clock:
        yield d
        d += dt.timedelta(days=1)


def north_bills(clock: str, upto: str | None = None) -> dict:
    """{(store_id, bill_no): (version, status, business_date)} as the Shop POS shows them at `clock`."""
    upto = upto or clock
    q = """select b.store_ref, b.bill_no, b.version, b.status, b.business_date from bill b
           join (select store_ref, bill_no, max(version) v from bill
                 where pos='pos_a' and published_on<=? group by 1,2) m
             on b.store_ref=m.store_ref and b.bill_no=m.bill_no and b.version=m.v
           where b.business_date<?"""
    return {(r[0], r[1]): (r[2], r[3], r[4]) for r in db().execute(q, (clock, upto))}


def north_line_count(clock: str) -> int:
    q = """select count(*) from line l join (select store_ref, bill_no, max(version) v from bill
             where pos='pos_a' and published_on<=? and business_date<? group by 1,2) m
           on l.store_ref=m.store_ref and l.bill_no=m.bill_no and l.version=m.v"""
    return db().execute(q, (clock, clock)).fetchone()[0]


def north_store_days(clock: str):
    """Every (store_id, date) the Shop POS has closed by `clock`, with its bill count (0 is possible)."""
    out = {}
    stores = [r[0] for r in db().execute("select pos_ref from store where pos='pos_a'")]
    from .catalog import START
    for d in closed_days(START, dt.date.fromisoformat(clock)):
        for s in stores:
            out[(s, d.isoformat())] = 0
    for (s, _), (_, _, bd) in north_bills(clock).items():
        out[(s, bd)] += 1
    return out


def net_sales_ex_tax(business_date_from: str, business_date_to: str, clock: str | None = None) -> dict:
    """{(store_code, business_date): net sales ex tax}. Paid bills, latest versions, business date in
    IST. A return is a paid bill with negative quantities, so it subtracts itself. Cancelled bills count zero."""
    clock = clock or "9999-12-31"
    q = """select s.plant_code, b.business_date,
                  sum(case when b.status='paid' then 1 else 0 end * l.qty * l.unit_price / (1 + l.tax_rate/100.0))
           from bill b join (select pos, store_ref, bill_no, max(version) v from bill where published_on<=? group by 1,2,3) m
             on b.pos=m.pos and b.store_ref=m.store_ref and b.bill_no=m.bill_no and b.version=m.v
           join line l on l.pos=b.pos and l.store_ref=b.store_ref and l.bill_no=b.bill_no and l.version=b.version
           join store s on s.pos_ref=b.store_ref
           where b.business_date between ? and ? group by 1,2"""
    return {(r[0], r[1]): round(r[2], 2) for r in db().execute(q, (clock, business_date_from, business_date_to))}


def north_store_day_totals(clock: str) -> dict:
    """{(store_id, business_date): (bills, lines, sum of qty*unit_price)} as the Shop POS shows them at `clock`."""
    q = """select b.store_ref, b.business_date, count(distinct b.bill_no), count(*), round(sum(l.qty*l.unit_price), 2)
           from bill b join (select store_ref, bill_no, max(version) v from bill
                 where pos='pos_a' and published_on<=? and business_date<? group by 1,2) m
             on b.store_ref=m.store_ref and b.bill_no=m.bill_no and b.version=m.v
           join line l on l.store_ref=b.store_ref and l.bill_no=b.bill_no and l.version=b.version
           group by 1,2"""
    return {(r[0], r[1]): (r[2], r[3], r[4]) for r in db().execute(q, (clock, clock))}


LATEST = """(select pos, store_ref, bill_no, max(version) v from bill where published_on<=? group by 1,2,3) m
             on b.pos=m.pos and b.store_ref=m.store_ref and b.bill_no=m.bill_no and b.version=m.v"""


def south_orders(upto: str) -> dict:
    """{(rest_id, order_id): status} of South orders on business days before `upto`."""
    return {(r[0], r[1]): r[2] for r in db().execute(
        "select store_ref, bill_no, status from bill where pos='pos_b' and business_date<?", (upto,))}


def north_qty(clock: str) -> dict:
    """{(store_code, business_date, sku): qty} of paid North bills, latest versions, as at `clock`."""
    q = f"""select s.plant_code, b.business_date, l.code, sum(l.qty) from bill b join {LATEST}
            join line l on l.store_ref=b.store_ref and l.bill_no=b.bill_no and l.version=b.version
            join store s on s.pos_ref=b.store_ref
            where b.pos='pos_a' and b.status='paid' and b.business_date<? group by 1,2,3"""
    return {(r[0], r[1], r[2]): r[3] for r in db().execute(q, (clock, clock))}


def stock_eod(store_codes, date_from: str, date_to: str) -> dict:
    """{(store_code, sku, date): physical stock at the end of the day}."""
    ph = ",".join("?" * len(store_codes))
    q = f"""select e.plant_code, i.sku, e.date, e.qty from physical_eod e join item i using (item_id)
            where e.plant_code in ({ph}) and e.date between ? and ?"""
    return {(r[0], r[1], r[2]): r[3] for r in db().execute(q, (*store_codes, date_from, date_to))}


def north_cost_of_sales(clock: str) -> dict:
    """{(month, store_code): qty x cost on the day of sale} for North stores, as at `clock`."""
    q = f"""select substr(b.business_date,1,7), s.plant_code,
                   sum(l.qty * (select cost from item_cost c where c.item_id=i.item_id and c.valid_from<=b.business_date
                                order by valid_from desc limit 1))
            from bill b join {LATEST}
            join line l on l.store_ref=b.store_ref and l.bill_no=b.bill_no and l.version=b.version
            join store s on s.pos_ref=b.store_ref join item i on i.sku=l.code
            where b.pos='pos_a' and b.status='paid' and b.business_date<? group by 1,2"""
    return {(r[0], r[1]): r[2] for r in db().execute(q, (clock, clock))}


def south_unmatched_codes() -> set:
    """South item codes the crosswalk leaves out and that were sold."""
    return {r[0] for r in db().execute("""select distinct l.code from line l join posb_item p on p.code=l.code
                                          where l.pos='pos_b' and p.in_crosswalk=0""")}


def correction_window() -> tuple[str, str]:
    """Two clocks that put a North correction between them: the first sees the day's first version,
    the second sees its last correction. Picks the earliest store-day corrected 5 or more days later."""
    r = db().execute("""select business_date, max(published_on) from bill where pos='pos_a' and version>1
                        group by store_ref, business_date
                        having julianday(max(published_on)) - julianday(business_date) >= 5
                        order by business_date limit 1""").fetchone()
    nxt = lambda d: (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()
    return nxt(r[0]), nxt(r[1])


def loyalty_daily(clock: str) -> dict:
    """{(store_code, business_date): (members, points)} from the loyalty API's transactions visible at `clock`."""
    from . import api
    from .catalog import BY_REF
    out = {}
    for r in api.loyalty_rows(db(), clock):
        bd = db().execute("select business_date from bill where store_ref=? and bill_no=? and version=1",
                          (r["store_id"], r["bill_no"])).fetchone()[0]
        k = (BY_REF[r["store_id"]].plant_code, bd)
        m, p = out.get(k, (set(), 0))
        m.add(r["member_id"])
        out[k] = (m, p + r["points"])
    return {k: (len(m), p) for k, (m, p) in out.items()}
