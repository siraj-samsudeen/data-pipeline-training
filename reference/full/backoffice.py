"""Reference: copy the back office database into bronze (mentors only).

Changed rows come by `updated_at`. Purchase orders cancelled in the back office are deleted there,
so their keys are compared in full and missing ones are marked deleted, never dropped.
"""
import os
import sqlite3
import sys

import duckdb

SRC = os.environ["BACKOFFICE_DB_PATH"]
WAREHOUSE = os.environ["WAREHOUSE_PATH"]

TABLES = {  # table: key columns
    "plants": ["plant_code"],
    "items": ["item_id"],
    "item_costs": ["item_id", "valid_from"],
    "purchase_orders": ["po_no"],
    "goods_receipts": ["gr_no"],
    "stock_counts": ["plant_code", "item_id", "counted_on"],
}


def main():
    src = sqlite3.connect(f"file:{SRC}?mode=ro", uri=True)
    w = duckdb.connect(WAREHOUSE)
    w.execute("create schema if not exists bronze")
    w.execute("create table if not exists bronze._backoffice_watermark(table_name varchar primary key, updated_at varchar)")
    for t, key in TABLES.items():
        cols = [r[1] for r in src.execute(f"pragma table_info({t})")]
        has_ts = "updated_at" in cols
        target = f"bronze.backoffice_{t}"
        w.execute(f"create table if not exists {target} as select * from (select {', '.join(f'null::varchar as {c}' for c in cols)}, null::timestamptz as deleted_at) where false")
        mark = (w.execute("select updated_at from bronze._backoffice_watermark where table_name=?", [t]).fetchone() or [""])[0]
        rows = src.execute(f"select * from {t} where {'updated_at > ?' if has_ts else '1=1 or ?'}", [mark]).fetchall()
        w.execute("begin")
        if rows:
            w.execute("create or replace temp table incoming as select * from " + target + " where false")
            w.executemany(f"insert into incoming values ({', '.join('?' * len(cols))}, null)", [list(map(lambda v: None if v is None else str(v), r)) for r in rows])
            on = " and ".join(f"{target}.{k} = incoming.{k}" for k in key)
            w.execute(f"delete from {target} using incoming where {on}")
            w.execute(f"insert into {target} select * from incoming")
            if has_ts:
                w.execute("insert or replace into bronze._backoffice_watermark values (?, ?)", [t, max(r[cols.index('updated_at')] for r in rows)])
        if t == "purchase_orders":  # hard deletes: compare every key
            keys = [r[0] for r in src.execute("select po_no from purchase_orders")]
            w.execute("create or replace temp table live_keys(po_no varchar)")
            w.executemany("insert into live_keys values (?)", [[k] for k in keys])
            w.execute(f"update {target} set deleted_at = now() where deleted_at is null and po_no not in (select po_no from live_keys)")
        w.execute("commit")
        print(f"{t}: {len(rows)} changed rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
