# Curriculum

## The idea

You will build a small data warehouse for a made-up grocery chain, one need at a time. Each lesson
starts with something the business needs or something that went wrong. You build the answer with
Claude Code. Then you prove it with the checker, and explain it to your mentor without AI.

The goal is two things at once:

1. **Use Claude Code well**: plan before building, read what it wrote, test, and undo when it goes wrong.
2. **Understand data work**: why runs fail, why numbers do not match, and what a warehouse promises.

Claude Code writes the code. You must be able to explain every line it wrote. If you cannot, ask it
to explain until you can, or ask it to write something simpler.

## Where you work

Run `uv run academy` in the kit folder. It opens a page in your browser with the lessons, and beside
them the world, the checker, the API calls and your explain-back notes. It runs only on your machine.
Everything it does is a command you can also type: `world` drives the world, `check` runs the
checker. Lessons in phases F to H ask you to work in the terminal, as you would on a real job.

## Every lesson goes the same way

1. **Read the need.** It is a story: what the business wants, or what broke.
2. **Set up the world.** Some lessons ask you to turn a dial: make the API flaky, cut a store off,
   or move the clock on.
3. **Understand the problem.** In Claude Code's plan mode, where it can read but not change
   anything, ask it to help you understand the problem, not to solve it. Write the outcome in your
   own words. Lessons with a quiz end this step with it: five questions, Claude Code closed, all five
   right to open the check.
4. **Choose the design.** Still in plan mode, ask for the design choices with their pros and cons,
   and decide yourself. Write the decision record. The only plan you approve is a list of tests.
5. **Build it test-first.** Out of plan mode, one test at a time: red (a test that fails for the
   reason you expect), green (the least code that passes), refactor. A commit for each.
6. **Check.** `check <lesson>` runs your pipeline against a private copy of the world and compares
   with what really happened. *PASS* or *NOT YET* with the reason. It is the outer test: red when you
   start, green when your last small test is.
7. **Explain back, without AI.** Each lesson ends with a few questions about your choices and your
   tests. Answer them to your mentor out loud, with Claude Code closed. If you get stuck, the lesson
   is not done.
8. **Commit and open a pull request.** One branch and one pull request per lesson, with your outcome
   statement, decision record and test list in it. Read Claude Code's diff before you push it. When
   there are two of you, review each other's pull requests before your mentor does.
9. **Record it.** The quiz and a passing check write `progress.json` in your project; your mentor's
   sign-off after the explain-back is added to it. Commit it with the lesson. Your mentor reads
   progress from there.

A01 is the first lesson written this way, with a quiz. The others still follow it in spirit; their
quizzes come next.

Lessons marked *mentor-checked* have no automatic check. The "Done when" line says what to show.

## The chain

| Store | Code | Region | Till system | Opens |
|---|---|---|---|---|
| Karama | 1001 KAR | North | Shop POS (an API you pull from) | 1-Feb |
| Bela | 1002 BEL | North | Shop POS | 1-Feb |
| Chandra | 1003 CHA | North | Shop POS | 1-Feb |
| Devi Night Mart | 1004 DEV | North | Shop POS; open 4 pm to 1:30 am | 1-Feb |
| Marina | 2001 MAR | South | South POS (it pushes orders to you) | 1-Mar |
| Silver Bay | 2002 SIL | South | South POS | 1-Mar |

The South chain is bought on 1-Mar and keeps its own tills, its own item codes and its own way of
selling loose rice by the kilo. A back office database holds items, prices, costs, purchase orders,
goods receipts and weekly stock counts. A few spreadsheets hold what people keep by hand: the store
list, the merchandise hierarchy, the South item crosswalk and the monthly sales targets.

The world runs from 1-Feb-2026 to 30-Apr-2026. Its clock is yours to move: `uv run world advance`.

## Phases

| Phase | What you learn | Lessons | Checked |
|---|---|---|---|
| [00 Start](lessons/00-start.md) | The academy, Claude Code, the world, your project | 00 | mentor |
| [A Pull an API](lessons/A-pull-an-api.md) | Load, rerun safely, catch up, retry, record runs, leases, corrections, completeness, dlt, a schedule, a skill of your own | A01–A11 | A01–A08 automatic |
| [B Other kinds of source](lessons/B-other-sources.md) | A database, deleted rows, a webhook, hand-kept files, a source that changes shape, personal data | B01–B07 | B01–B03, B06, B07 automatic |
| [C Silver: clean one source](lessons/C-silver.md) | dbt, the business date, net sales, tests, incremental builds, freshness | C01–C06 | C01–C02 automatic |
| [D Conform: make sources agree](lessons/D-conform.md) | One store list, item crosswalk, unmapped buckets, the financial calendar, one sales table, history | D01–D06 | D01–D05 automatic |
| [E Gold: answer the business](lessons/E-gold.md) | Targets, stock on hand, stock-outs, margin, late corrections, a report | E01–E06 | E01–E05 automatic |
| [F Run it](lessons/F-operate.md) | Health readout, reconciliation, incidents, backfills, Claude Code at full stretch | F01–F06 | mentor |
| [G Deploy](lessons/G-deploy.md) | Containers, a local Railway, environments, releases, rollbacks, shutdowns | G01–G10 | mentor |
| [H MotherDuck](lessons/H-motherduck.md) | What changes in the cloud: one database per source and layer, one writer, shares, views | H01–H07 | mentor |
| [X Capstone](lessons/X-capstone.md) | A new source, end to end, on your own | X01 | automatic, then a presentation |

A lesson takes one to three hours. Phase A is the foundation; do not skip ahead of it.

## The contract between your project and the checker

Your project has a `training.toml` that tells the checker how to run your pipeline:

```toml
[commands]
load = "uv run python pipeline.py load"
reload = "uv run python pipeline.py reload --from {date_from} --to {date_to}"
load_backoffice = "uv run python backoffice.py"
receive = "uv run python south.py receive"
load_south = "uv run python south.py load"
build = "uv run dbt build --project-dir dbt"
load_loyalty = "uv run python loyalty.py"
```

You add each command when a lesson asks for it. The checker sets these environment variables, and
your code must read them (from lesson A01 on, nothing is hard-coded):

| Variable | What it is |
|---|---|
| `POS_API_URL`, `POS_API_KEY` | where the Shop POS answers, and its key |
| `WAREHOUSE_PATH` | the DuckDB file to write |
| `CONTROL_DB_PATH` | the SQLite file for the control plane (A05) |
| `LEASE_SECONDS` | how long a lease lasts without a heartbeat (A06) |
| `BACKOFFICE_DB_PATH` | the back office database (B01) |
| `SOUTH_PORT`, `LANDING_DIR` | where your webhook receiver listens, and where it lands deliveries (B03) |
| `BUSINESS_FILES_DIR` | the folder with the hand-kept CSV files (B04) |
| `CUSTOMER_KEY_SALT` | yours to set, never committed (B07); the checker leaves it alone |

On your own machine, keep these in a `.env` file that git ignores. The checker's values win.

## Claude Code skills, lesson by lesson

| Lesson | The Claude Code habit it practises |
|---|---|
| 00 | Starting a session in a project; a `CLAUDE.md` you write yourself |
| A01 | Plan mode: read the plan before any code |
| A02 | Ask for a test that fails first, then the fix |
| A03 | Paste the checker's output and ask for a diagnosis before a fix |
| A04 | Make it show you, not tell you: turn a dial, read the request log |
| A05 | Design first: you decide the table and the words, it writes the code |
| A06 | Undo: commit before a risky change, and roll back with git when it goes wrong |
| A07 | Reading documentation: the API's own docstring |
| A08 | SQL with an explanation of every clause |
| A09 | Refactor under a green check: same behaviour, new library |
| A11 | Writing a skill for a task you repeat |
| B | Ask for two designs and their trade-offs before choosing |
| C | You write the dbt tests; it writes the models |
| D | Profiling data with it before deciding anything |
| E | Asking it to prove a number by another route |
| F | Using it to investigate an incident from your own logs; subagents, worktrees and handovers (F06) |
| G | Running commands it suggests only after you can say what each does |
| H | Reading the docs of a new service together, and checking claims against the docs |
| X | Planning and building something new with no lesson to follow |

## For mentors

Your view of everyone's progress: clone each trainee's project, pull, and run
`uv run academy --mentor ../trainees/*`. It reads each `progress.json`: a green dot is signed off, a
blue one has passed its check and waits for the explain-back.


- **Run the checks yourself** on a trainee's project before the explain-back. Never accept "it passes" in words.
- **Sign off** after the explain-back, in their academy (Check tab) or with
  `uv run --project <kit> check signoff a01 --by <your name>` in their project folder.
- **Read the quiz attempts** in the mentor view: the misunderstandings a trainee hit on the way are
  the questions to ask. `reference/mentor-notes/<lesson>.md` has what each step should produce.
- **The explain-back is the real test.** If the trainee cannot answer without AI, the lesson goes on.
  Ask why, not what: "Why delete before insert?" not "What does line 40 do?".
- **Turn dials they do not expect.** After phase A, a quiet `world dial flaky 0.2` before their next
  run tells you whether retries are real.
- **Keep questions in one place.** Trainees post blockers in one thread; you answer in batches.
- `reference/` is a working solution. Do not give it to trainees. Use it to tell a design choice
  from a mistake.
- Each lesson's "In real life" line says where the same problem shows up in a real warehouse.
