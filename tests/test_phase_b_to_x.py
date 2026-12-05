"""Phases B-E and the capstone: the checks pass on the reference and fail on the mistake each lesson is about.

Slow (10-15 minutes): uv run pytest tests/test_phase_b_to_e.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REF = Path(__file__).resolve().parents[1] / "reference" / "full"


def project(tmp_path, breakage=None):
    d = tmp_path / "proj"
    shutil.copytree(REF, d)
    (d / "training.toml").write_text((d / "training.toml").read_text().replace("python ", f"{sys.executable} "))
    for path, edits in (breakage or {}).items():
        src = (d / path).read_text()
        for old, new in edits:
            assert old in src, f"breakage does not apply to {path}: {old!r}"
            src = src.replace(old, new)
        (d / path).write_text(src)
    return d


def check(d, lesson):
    p = subprocess.run([sys.executable, "-m", "checks.cli", lesson], cwd=d, capture_output=True, text=True, timeout=1800)
    return p.returncode, p.stdout + p.stderr


@pytest.mark.parametrize("phase,n", [("b", 5), ("c", 2), ("d", 5), ("e", 5), ("x", 1)])
def test_reference_passes(tmp_path, phase, n):
    code, out = check(project(tmp_path), phase)
    assert code == 0 and out.count("PASS") == n, out


BROKEN = {
    "b01": ("keeps the old version of a changed row", {"backoffice.py": [
        ('            w.execute(f"delete from {target} using incoming where {on}")\n', "")]}),
    "b02": ("never notices a deleted row", {"backoffice.py": [
        ('w.execute(f"update {target} set deleted_at = now()', 'w.execute(f"select 1 from {target} where 1=0 and now() is not null --')]}),
    "b03": ("stores a duplicate delivery twice", {"south.py": [
        ("primary key(rest_id, order_id)", "note varchar"), ("insert or replace into", "insert into")]}),
    "b06": ("loads blanks when a field is renamed", {"pipeline.py": [
        ('missing = [f for f in LINE_FIELDS if f not in l]', 'missing = []'),
        ('float(l["unit_price"])', '(float(l["unit_price"]) if "unit_price" in l else None)')]}),
    "b07": ("stores the phone number", {"pipeline.py": [('customer_key(b.get("customer_phone"))', 'b.get("customer_phone")')]}),
    "x01": ("starts from the beginning every time", {"loyalty.py": [
        ("""c.execute("insert or replace into watermark values ('loyalty_cursor', ?)", (cursor,))""", "pass")]}),
    "c01": ("takes the business date from the bill's IST timestamp", {"sql/01_silver_north_sales.sql": [
        ("cast(b.business_date as date) as business_date", "cast(timezone('Asia/Kolkata', b.billed_at) as date) as business_date")]}),
    "c02": ("counts cancelled orders as sales", {"sql/02_silver_south_sales.sql": [("where o.status = 'Success'", "")]}),
    "d02": ("does not list unmatched items", {"sql/04_cross_south_item_map.sql": [("where m.sku is null", "where m.sku is null and false")]}),
    "d03": ("drops items the hierarchy lacks", {"sql/05_cross_items.sql": [("left join read_csv", "join read_csv")]}),
    "d04": ("names the financial year by the year it starts in", {"sql/06_cross_calendar.sql": [
        ("+ case when month(d) >= 4 then 1 else 0 end", "- case when month(d) < 4 then 1 else 0 end")]}),
    "d05": ("drops South sales the crosswalk does not know", {"sql/07_gold_sales_daily.sql": [
        ("left join silver_cross.south_item_map m", "join silver_cross.south_item_map m")]}),
    "e01": ("joins targets on the name as typed", {"sql/08_gold_sales_vs_target.sql": [("('Devi Nite Mart', 'Devi Night Mart')", "('x', 'y')")]}),
    "e02": ("dates receipts by when they were posted", {"sql/09_gold_stock_on_hand.sql": [
        ("cast(received_on as date) as d", "cast(posted_on as date) as d")]}),
    "e03": ("counts only negative stock as out of stock", {"sql/10_gold_availability.sql": [("qty_on_hand <= 0", "qty_on_hand < 0")]}),
    "e04": ("uses today's cost for old sales", {"sql/11_gold_margin.sql": [("k.valid_from <= s.business_date", "k.valid_from <= date '2026-12-31'")]}),
    "e05": ("never picks up corrections", {"pipeline.py": [('changes = get(f"/changes?since={since}")["changes"]', "changes = []")]}),
}


@pytest.mark.parametrize("lesson", sorted(BROKEN))
def test_broken_solution_fails(tmp_path, lesson):
    why, edits = BROKEN[lesson]
    code, out = check(project(tmp_path, edits), lesson)
    assert code != 0 and "NOT YET" in out, f"{lesson} should catch a solution that {why}:\n{out}"
