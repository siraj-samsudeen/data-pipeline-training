"""Reference: the capstone's loyalty source (mentors only). A cursor-paged API: keep the last cursor and
carry on from it next time. Transactions are keyed by txn_id, so a page fetched twice changes nothing."""
import sqlite3
import sys

import duckdb

from pipeline import CONTROL, WAREHOUSE, get


def main():
    c = sqlite3.connect(CONTROL, isolation_level=None)
    c.execute("create table if not exists watermark(name text primary key, value text)")
    cursor = (c.execute("select value from watermark where name='loyalty_cursor'").fetchone() or [None])[0]
    w = duckdb.connect(WAREHOUSE)
    w.execute("""create schema if not exists bronze;
    create table if not exists bronze.loyalty_transactions(txn_id varchar primary key, member_id varchar, store_id varchar,
        bill_no varchar, earned_at timestamptz, points integer, loaded_at timestamptz)""")
    n = 0
    while True:
        page = get("/loyalty/transactions?limit=200" + (f"&cursor={cursor}" if cursor else ""))
        rows = page["transactions"]
        if rows:
            w.executemany("insert or replace into bronze.loyalty_transactions values (?,?,?,?,?,?,now())",
                          [[r["txn_id"], r["member_id"], r["store_id"], r["bill_no"], r["earned_at"], r["points"]] for r in rows])
        n += len(rows)
        if page["next_cursor"]:  # saved after the page is in the warehouse: a crash re-fetches, never skips
            cursor = page["next_cursor"]
            c.execute("insert or replace into watermark values ('loyalty_cursor', ?)", (cursor,))
        if not page["has_more"]:
            break
    print(f"{n} loyalty transactions loaded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
