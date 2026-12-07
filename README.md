# Data pipeline training

Learn to build a data warehouse by building one, with Claude Code doing the typing and you doing the
understanding. Everything here is made up: a small grocery chain with six stores, two till systems, a
back office and a few spreadsheets. It runs on your laptop. Nothing to sign up for until the last phase.

## What you need

- [uv](https://docs.astral.sh/uv/) and Python 3.12+
- [Claude Code](https://docs.claude.com/en/docs/claude-code)
- Docker, for phase G only
- A free MotherDuck account, for the last lesson of phase H only

## Start

```bash
git clone <this repo> data-pipeline-training
cd data-pipeline-training
uv sync
uv run academy           # opens the training in your browser
```

The academy holds the lessons, the world's controls, the checker and your notes. Start with lesson 00.
Prefer a terminal? `uv run world --help` and `uv run check --help` do everything the academy does.

You build your own pipeline in **a separate folder** (your project). This repo is the world and the
checker; your project is your work. From your project folder:

```bash
uv run --project ../data-pipeline-training check a01
```

## What is in here

| Folder | What it is |
|---|---|
| `academy/` | The browser front: lessons, world controls, checks, notes, and a mentor view. `uv run academy --help` |
| `toyworld/` | The made-up chain: its tills, back office and files. `uv run world --help` |
| `checks/` | The checker. It runs your pipeline against a private copy of the world and compares with what really happened. |
| `lessons/` | One file per phase. Each lesson starts from a need, not a tool. |
| `reference/` | Mentors only: a working solution, and the tests that prove every check passes on it and fails on the mistake it is about. |

## For mentors

`uv run pytest tests` proves the checks: they pass on `reference/` and fail on a broken copy for
each lesson. It takes about 20 minutes. The mentor view: `uv run academy --mentor <trainee folders…>`. Read [`CURRICULUM.md`](CURRICULUM.md) § For mentors.
