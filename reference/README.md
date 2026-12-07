# Reference solutions (mentors only)

Working solutions, written to be read, not admired: plain Python, DuckDB and SQLite, no frameworks.
A trainee's solution will look different. It must pass the same checks and survive the same explain-back.

| Folder | Covers |
|---|---|
| `phase_a/` | A01–A08: the Shop POS load, control plane, lease, corrections, completeness view |
| `full/` | Everything checked automatically, A to E, B06–B07 and the capstone X01 (`loyalty.py`). `build.py` runs `sql/*.sql` in order: the same models a trainee writes in dbt |

`tests/` proves the checks, and drives the academy over HTTP. The checks pass on these folders, and fail on a copy broken in the way each
lesson is about. When you change a check, run `uv run pytest tests`.

Two mistakes worth knowing, because the reference made them first:

- **The corrections watermark moved too early.** The first version saved "asked `/changes` up to
  today" before loading the corrected days. A run killed in between forgot those corrections for good.
  A06's kill test caught it. The mark moves only when the run ends with every store-day loaded.
- **The night store's business date.** Dating a bill by its IST calendar date puts Devi Night Mart's
  after-midnight bills on the wrong day, and stock no longer adds up. The business date is the
  trading day the POS reports; never derive it from `billed_at`.
