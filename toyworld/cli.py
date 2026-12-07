"""`world`: run the toy chain.

  world init [--seed 7] [--clock 2026-02-04]   create the world (wipes the old one)
  world status                                 clock, dials, what has been delivered
  world serve [--port 8700] [--host 0.0.0.0]   run the Shop POS API (North stores)
  world advance [DAYS]                         move the clock on (default 1 day); refreshes the back office
                                               and delivers South POS orders if a webhook URL is set
  world clock YYYY-MM-DD                       set the clock (it may also go back, for re-runs)
  world dial NAME VALUE                        flaky 0.2 | rate_limit 5 | slow_ms 800 | duplicates 0.05
                                               | shape new_field|renamed|string_numbers (shape "" to undo)
  world dial reset                             all dials back to calm
  world outage S03:2026-02-05 [--off]          make one store-day fail until switched off
  world south-url URL                          where the South POS sends its orders (your webhook)
  world south-push                             deliver South POS orders now
"""
import argparse
import datetime as dt
import shutil

from . import catalog as c
from . import exports, model, state


def main(argv=None):
    p = argparse.ArgumentParser(prog="world", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--seed", type=int, default=7); i.add_argument("--clock", default="2026-02-04")
    sub.add_parser("status")
    sv = sub.add_parser("serve"); sv.add_argument("--port", type=int, default=8700)
    sv.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to let containers reach it (phase G)")
    a = sub.add_parser("advance"); a.add_argument("days", type=int, nargs="?", default=1)
    ck = sub.add_parser("clock"); ck.add_argument("date")
    d = sub.add_parser("dial"); d.add_argument("name"); d.add_argument("value", nargs="?")
    o = sub.add_parser("outage"); o.add_argument("store_day"); o.add_argument("--off", action="store_true")
    u = sub.add_parser("south-url"); u.add_argument("url")
    sub.add_parser("south-push")
    args = p.parse_args(argv)

    if args.cmd == "init":
        if state.HOME.exists():
            shutil.rmtree(state.HOME)
        state.HOME.mkdir(parents=True)
        model.build(state.TRUTH, seed=args.seed)
        s = {"seed": args.seed, "clock": args.clock, "dials": dict(state.DEFAULT_DIALS)}
        state.save(s)
        exports.write_csvs(args.seed)
        exports.write_backoffice(state.today(s))
        print(f"World created (seed {args.seed}). Today is {args.clock}. Business files are in {state.OUT}")
        return
    s = state.load()
    if args.cmd == "status":
        print(f"today: {s['clock']}   (closed days end the day before)")
        print("dials:", {k: v for k, v in s["dials"].items() if v} or "calm")
        print("South POS webhook:", s.get("pos_b_url") or "not set", "| delivered up to:", s.get("pos_b_pushed_until") or "-")
        print("files:", state.OUT)
    elif args.cmd == "serve":
        from . import api
        api.serve(args.port, args.host)
    elif args.cmd in ("advance", "clock"):
        new = state.today(s) + dt.timedelta(days=args.days) if args.cmd == "advance" else dt.date.fromisoformat(args.date)
        last = c.END + dt.timedelta(days=1)
        if new > last:
            raise SystemExit(f"The world ends on {c.END}; the clock can go up to {last}.")
        s["clock"] = new.isoformat()
        if args.cmd == "clock" and s.get("pos_b_pushed_until") and s["pos_b_pushed_until"] >= s["clock"]:
            s["pos_b_pushed_until"] = (new - dt.timedelta(days=1)).isoformat()
        state.save(s)
        exports.write_backoffice(new)
        print(f"Today is {new}.")
        if s.get("pos_b_url"):
            print(exports.push_south(s, new))
    elif args.cmd == "dial":
        if args.name == "reset":
            s["dials"] = dict(state.DEFAULT_DIALS)
        elif args.name not in state.DEFAULT_DIALS or args.name == "outages":
            raise SystemExit(f"Dials: {', '.join(k for k in state.DEFAULT_DIALS if k != 'outages')}")
        else:
            kind = type(state.DEFAULT_DIALS[args.name])
            if kind is str:
                if args.value not in ("", "new_field", "renamed", "string_numbers"):
                    raise SystemExit("shape is one of: new_field, renamed, string_numbers, or \"\" for none")
                s["dials"][args.name] = args.value
            else:
                s["dials"][args.name] = kind(float(args.value))
        state.save(s)
        print("dials:", {k: v for k, v in s["dials"].items() if v} or "calm")
    elif args.cmd == "outage":
        out = set(s["dials"]["outages"])
        out.discard(args.store_day) if args.off else out.add(args.store_day)
        s["dials"]["outages"] = sorted(out)
        state.save(s)
        print("outages:", s["dials"]["outages"] or "none")
    elif args.cmd == "south-url":
        s["pos_b_url"] = args.url
        state.save(s)
        print("South POS will send orders to", args.url)
    elif args.cmd == "south-push":
        print(exports.push_south(s, state.today(s)))


if __name__ == "__main__":
    main()
