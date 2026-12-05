"""Phase A: one source, pulled from an API, until it is boring."""
import time

from checks.harness import Fail, truth

STORES = ["S01", "S02", "S03", "S04"]


def bronze_matches(w, clock, what):
    """Bronze holds exactly what the Shop POS shows at `clock`: every bill once, its latest version, its lines."""
    dup = w.sql("select store_id, bill_no, count(*) from bronze.pos_bills group by 1,2 having count(*)>1 limit 3")
    if dup:
        raise Fail(f"{what}: bills appear more than once in bronze.pos_bills, e.g. {dup}. Each (store_id, bill_no) once.")
    dupl = w.sql("select store_id, bill_no, line_no, count(*) from bronze.pos_bill_lines group by 1,2,3 having count(*)>1 limit 3")
    if dupl:
        raise Fail(f"{what}: lines appear more than once in bronze.pos_bill_lines, e.g. {dupl}.")
    want = truth.north_store_day_totals(clock)
    got = {(r[0], r[1]): (r[2], r[3], r[4]) for r in w.sql("""
        select b.store_id, cast(b.business_date as varchar), count(distinct b.bill_no), count(l.line_no),
               round(sum(l.qty*l.unit_price), 2)
        from bronze.pos_bills b left join bronze.pos_bill_lines l on l.store_id=b.store_id and l.bill_no=b.bill_no
        group by 1,2""")}
    missing = sorted(set(want) - set(got))
    extra = sorted(set(got) - set(want))
    if missing:
        raise Fail(f"{what}: these store-days are closed but not in bronze: {fmt(missing)}")
    if extra:
        raise Fail(f"{what}: bronze has store-days the POS has not closed yet (or a wrong business_date): {fmt(extra)}")
    wrong = [(k, want[k], got[k]) for k in want if want[k][0] != got[k][0] or want[k][1] != got[k][1] or abs(want[k][2] - got[k][2]) > 0.05]
    if wrong:
        k, a, b = wrong[0]
        raise Fail(f"{what}: {len(wrong)} store-days differ from the POS. First: {k[0]} {k[1]}: the POS shows "
                   f"{a[0]} bills, {a[1]} lines, value {a[2]}; bronze has {b[0]} bills, {b[1]} lines, value {b[2]}.")
    return len(want)


def fmt(keys, n=5):
    s = ", ".join(f"{a} {b}" for a, b in keys[:n])
    return s + (f" and {len(keys) - n} more" if len(keys) > n else "")


def bills_requested(w):
    return sorted({(r["query"].get("store"), r["query"].get("date")) for r in w.requests() if r["path"] == "/bills"})


# ---------------------------------------------------------------- lessons

def a01(w):
    w.start("2026-02-02")
    p = w.run("load")
    w.must_succeed(p, "The first load")
    n = bronze_matches(w, "2026-02-02", "After one load on 2-Feb")
    return [f"bronze holds every bill and line of 1-Feb for {n} stores, matching the POS"]


def a02(w):
    w.start("2026-02-03")
    w.must_succeed(w.run("load"), "The first load")
    w.must_succeed(w.run("load"), "The same load, run again")
    bronze_matches(w, "2026-02-03", "After running the load twice")
    w.must_succeed(w.run("load"), "A third run")
    bronze_matches(w, "2026-02-03", "After running the load three times")
    return ["running the load again changes nothing: no duplicates, nothing lost"]


def a03(w):
    w.start("2026-02-03")
    w.must_succeed(w.run("load"), "The load on 3-Feb")
    w.clock("2026-02-09")
    w.clear_requests()
    w.must_succeed(w.run("load"), "The load on 9-Feb, after six days nobody ran it")
    n = bronze_matches(w, "2026-02-09", "After catching up on 9-Feb")
    corrected = {(r[0], r[1]) for r in truth.db().execute(
        "select store_ref, business_date from bill where pos='pos_a' and version>1 and published_on>'2026-02-03' and published_on<='2026-02-09'")}
    again = [d for d in bills_requested(w) if d[1] < "2026-02-03" and d not in corrected]
    if again:
        raise Fail(f"The catch-up load fetched days it already had: {fmt(again)}. Fetch only what is new.")
    w.clear_requests()
    w.must_succeed(w.run("reload", date_from="2026-02-04", date_to="2026-02-05"), "The on-demand reload of 4-5 Feb")
    asked = bills_requested(w)
    want = sorted((s, d) for s in STORES for d in ["2026-02-04", "2026-02-05"])
    days = sorted({k for k in asked})
    if [k for k in days if k[1] not in ("2026-02-04", "2026-02-05")]:
        raise Fail(f"The reload of 4-5 Feb fetched other days too: {fmt([k for k in days if k[1] not in ('2026-02-04', '2026-02-05')])}")
    if [k for k in want if k not in days]:
        raise Fail(f"The reload of 4-5 Feb did not fetch {fmt([k for k in want if k not in days])}")
    bronze_matches(w, "2026-02-09", "After the reload")
    return [f"one run catches up every missed day ({n} store-days), fetching only new ones",
            "a reload fetches exactly the days asked for, and leaves bronze correct"]


def a04(w):
    w.start("2026-02-06")
    w.dial(flaky=0.3, rate_limit=15)
    p = w.run("load", timeout=400)
    w.must_succeed(p, "The load against a flaky, rate-limited POS")
    codes = [r["status"] for r in w.requests()]
    w.calm()
    bronze_matches(w, "2026-02-06", "After a load against a flaky POS")
    return [f"the load finished despite {codes.count(500)} server errors and {codes.count(429)} 'slow down' answers "
            f"({p.seconds:.0f}s)"]


def latest_run(w):
    r = w.control_sql("select run_id, status, started_at, finished_at from run order by started_at desc, rowid desc limit 1")
    if not r:
        raise Fail("The control database has a `run` table but no runs in it.")
    return r[0]


def events(w, run_id):
    return {(r[0], str(r[1])): (r[2], r[3]) for r in w.control_sql(
        "select store_id, business_date, status, rows from event where run_id=?", (run_id,))}


def a05(w):
    w.start("2026-02-05")
    w.dial(outages=["S03:2026-02-03"])
    p = w.run("load")
    if p.returncode == 0:
        raise Fail("A run that could not load S03 on 3-Feb exited with 0. Exit with 1 when any store-day failed, "
                   "so the scheduler can tell.")
    run_id, status, started, finished = latest_run(w)
    if status != "partial":
        raise Fail(f"A run that loaded everything except one store-day should be 'partial'; it is {status!r}.")
    if not finished:
        raise Fail("The run has no finished_at. Record when it ended.")
    ev = events(w, run_id)
    if ev.get(("S03", "2026-02-03"), (None,))[0] != "source_error":
        raise Fail(f"S03 on 3-Feb should have an event with status 'source_error'; found {ev.get(('S03', '2026-02-03'))}.")
    want = truth.north_store_day_totals("2026-02-05")
    for k, (bills, _l, _v) in want.items():
        if k == ("S03", "2026-02-03"):
            continue
        if k not in ev:
            raise Fail(f"No event for {k[0]} {k[1]} in run {run_id}. Record one event per store-day the run attempted.")
        if ev[k] != ("ok", bills):
            raise Fail(f"Event for {k[0]} {k[1]} is {ev[k]}; expected ('ok', {bills}) — status and the number of bills loaded.")
    w.dial(outages=[])
    w.clear_requests()
    w.must_succeed(w.run("load"), "The next run, after the store came back")
    run2, status2, *_ = latest_run(w)
    if status2 != "ok":
        raise Fail(f"The next run should be 'ok'; it is {status2!r}.")
    asked = bills_requested(w)
    if asked != [("S03", "2026-02-03")]:
        raise Fail(f"The next run should fetch only the failed store-day (S03 3-Feb); it fetched {fmt(asked)}.")
    bronze_matches(w, "2026-02-05", "After the retry")
    return ["a failed store-day makes the run 'partial', exits 1, and records 'source_error'",
            "every other store-day has an 'ok' event with its bill count",
            "the next run fetches only the failed store-day and the run is 'ok'"]


def a06(w):
    w.lease_seconds = 3
    w.start("2026-02-15")
    w.dial(slow_ms=60)
    a = w.start_bg("load")
    time.sleep(4.5)  # longer than the lease: the first run must keep its lease alive
    if a.poll() is not None:
        raise Fail("The slowed-down load finished in under 4.5s, so the lease could not be tested. Is it loading 14 days of 4 stores?")
    b = w.run("load", timeout=30)
    still = a.poll() is None
    out_a = a.communicate(timeout=300)
    if not still:
        raise Fail("The second run waited for the first to finish. It should see the lease and stop at once.")
    if b.returncode != 0:
        raise Fail(f"A run that finds another run holding the lease should stop quietly with exit 0; it exited {b.returncode}.")
    if a.returncode != 0:
        raise Fail(f"The first run failed (exit {a.returncode}) when a second one started. Last output: {out_a[1][-500:]}")
    running = w.control_sql("select count(*) from run where status='running'")[0][0]
    if running:
        raise Fail("A run is still 'running' after every run finished.")
    loaded_twice = w.control_sql("select store_id, business_date, count(*) from event where status='ok' group by 1,2 having count(*)>1")
    if loaded_twice:
        raise Fail(f"Two runs loaded the same store-day: {fmt(loaded_twice)}. Only the lease holder may load.")
    bronze_matches(w, "2026-02-15", "After two overlapping runs")

    w.clock("2026-02-28")
    c = w.start_bg("load")
    time.sleep(2)
    w.kill(c)
    dead = w.control_sql("select run_id from run where status='running'")
    if not dead:
        raise Fail("After the plug was pulled no run is 'running'. Record the run as 'running' when it starts.")
    time.sleep(w.lease_seconds + 1)
    w.calm()
    w.must_succeed(w.run("load"), "The run after the crash")
    st = w.control_sql("select status from run where run_id=?", (dead[0][0],))[0][0]
    if st != "died":
        raise Fail(f"The run that was killed is still {st!r}. The next run should mark it 'died'.")
    bronze_matches(w, "2026-02-28", "After recovering from a killed run")
    return ["a second run stops at once while the first holds a heartbeat-renewed lease",
            "a killed run is marked 'died' by the next run, which finishes the job"]


def a07(w):
    w.start("2026-02-02")
    first, second = truth.correction_window()
    w.clock(first)
    w.must_succeed(w.run("load"), f"The load on {first}")
    w.clock(second)
    w.must_succeed(w.run("load"), f"The load on {second}")
    corrected = w.sql("select count(*) from bronze.pos_bills where version > 1")[0][0]
    bronze_matches(w, second, "After the POS corrected a day you had already loaded")
    if not corrected:
        raise Fail(f"No bill in bronze has version > 1, but the POS corrected bills before {second}.")
    return [f"corrected days are reloaded: bronze holds {corrected} bills at their latest version, and no stale lines"]


def a08(w):
    w.start("2026-02-06")
    w.dial(outages=["S02:2026-02-04"])
    w.run("load")
    def view():
        return {(r[0], str(r[1])): r[2] for r in w.control_sql("select store_id, business_date, state from store_day_status")}
    v = view()
    want = {(s, d): "loaded" for s in STORES for d in ["2026-02-01", "2026-02-02", "2026-02-03", "2026-02-04", "2026-02-05"]}
    want[("S02", "2026-02-04")] = "failed"
    if v != want:
        diff = sorted(k for k in set(v) | set(want) if v.get(k) != want.get(k))
        raise Fail(f"store_day_status is wrong for {len(diff)} store-days, e.g. {diff[0]}: expected "
                   f"{want.get(diff[0])!r}, found {v.get(diff[0])!r}.")
    w.dial(outages=[])
    w.run("load")
    v = view()
    if v.get(("S02", "2026-02-04")) != "loaded":
        raise Fail(f"After a successful retry S02 4-Feb should be 'loaded' (the latest attempt wins); it is {v.get(('S02', '2026-02-04'))!r}.")
    return ["store_day_status shows one row per store-day: 'failed' until a retry succeeds, then 'loaded'"]


LESSONS = {"a01": a01, "a02": a02, "a03": a03, "a04": a04, "a05": a05, "a06": a06, "a07": a07, "a08": a08}
