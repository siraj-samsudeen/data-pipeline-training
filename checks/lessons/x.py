"""Phase X: the capstone. A new source, end to end, on your own."""
from checks.harness import Fail, truth


def x01(w):
    w.start("2026-02-06")
    for clock in ("2026-02-06", "2026-02-15"):
        w.clock(clock)
        w.must_succeed(w.run("load"), f"The POS load on {clock}")
        w.must_succeed(w.run("load_backoffice"), f"The back office copy on {clock}")
        rec = w.start_bg("receive")
        try:
            w.wait_for_port(w.south_port, rec)
            w.push_south()
            w.must_succeed(w.run("load_south"), "Loading South orders")
        finally:
            w.kill(rec)
        w.must_succeed(w.run("load_loyalty"), f"The loyalty load on {clock}")
        w.must_succeed(w.run("load_loyalty"), f"The loyalty load on {clock}, run again")
        w.must_succeed(w.run("build", timeout=600), f"The build on {clock}")
    fresh = [r for r in w.requests() if r["path"] == "/loyalty/transactions" and "cursor" not in r["query"]]
    if len(fresh) > 1:
        raise Fail(f"The loyalty load started from the beginning {len(fresh)} times. Keep the last cursor and carry on from it.")
    want = truth.loyalty_daily("2026-02-15")
    got = {(r[0], str(r[1])): (r[2], r[3]) for r in w.sql("select store_code, business_date, members, points from gold.loyalty_daily")}
    bad = sorted(k for k in set(want) | set(got) if want.get(k) != got.get(k))
    if bad:
        k = bad[0]
        hint = " The night store's points belong to the bill's business date." if all(b[0] == "1004" for b in bad) else ""
        raise Fail(f"gold.loyalty_daily differs for {len(bad)} store-days. First: {k}: expected (members, points) "
                   f"{want.get(k)}, found {got.get(k)}.{hint}")
    return [f"loyalty points for {len(want)} store-days match, loaded once each, resumed from the last cursor"]


LESSONS = {"x01": x01}
