"""The checks pass on the reference solution and fail on solutions broken in the way each lesson is about.

Slow (a few minutes): uv run pytest tests -x
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference" / "phase_a"


def project(tmp_path, breakage=None):
    d = tmp_path / "proj"
    shutil.copytree(REF, d)
    (d / "training.toml").write_text((d / "training.toml").read_text().replace("python ", f"{sys.executable} "))
    src = (d / "pipeline.py").read_text()
    for old, new in breakage or []:
        assert old in src, f"breakage does not apply: {old!r}"
        src = src.replace(old, new)
    (d / "pipeline.py").write_text(src)
    # a trainee who has passed A01's quiz: its check is locked until then (tests/test_quiz.py)
    (d / "progress.json").write_text('{"lessons": {"a01": {"quiz": {"passed_at": "2026-02-02T00:00:00Z"}}}}')
    return d


def check(d, lesson):
    p = subprocess.run([sys.executable, "-m", "checks.cli", lesson], cwd=d, capture_output=True, text=True, timeout=900)
    return p.returncode, p.stdout + p.stderr


def test_reference_passes_phase_a(tmp_path):
    code, out = check(project(tmp_path), "a")
    assert code == 0, out
    assert out.count("PASS") == 8


BROKEN = {
    # lesson: (what the trainee got wrong, the edit that breaks it)
    "a02": ("forgets what it loaded and appends",
            [('    w.execute("delete from bronze.pos_bills where store_id=? and business_date=?", [store, day])\n', ""),
             ("primary key(store_id, bill_no)", "loaded_flag integer"),
             ("primary key(store_id, bill_no, line_no)", "loaded_flag integer"),
             ("if (s, d.isoformat()) not in done]", "]")]),
    "a03": ("reloads every day on every run",
            [("if (s, d.isoformat()) not in done]", "]")]),
    "a04": ("gives up on the first error",
            [("def get(path, tries=8):", "def get(path, tries=1):")]),
    "a05": ("never says it failed",
            [("return 1 if failed else 0", "return 0")]),
    "a06": ("takes the lease even when it is held",
            [("if row and row[1] > time.time():", "if False:")]),
    "a07": ("ignores corrections",
            [('changes = get(f"/changes?since={since}")["changes"]', "changes = []")]),
    "a08": ("reports the first attempt, not the latest",
            [("order by at desc, rowid desc", "order by at, rowid")]),
}


@pytest.mark.parametrize("lesson", sorted(BROKEN))
def test_broken_solution_fails(tmp_path, lesson):
    why, edit = BROKEN[lesson]
    code, out = check(project(tmp_path, edit), lesson)
    assert code != 0 and "NOT YET" in out, f"{lesson} should catch a pipeline that {why}:\n{out}"
