# A Pull an API

The North stores' tills report to the Shop POS, an HTTP API. In this phase you take its bills into
your warehouse, and keep doing so when things go wrong. By the end, loading is boring. That is the goal.

The Shop POS (`toyworld/api.py` has the details):

| Call | Answer |
|---|---|
| `GET /today` | the shop's date |
| `GET /stores` | the four North stores |
| `GET /bills?store=S01&date=2026-02-01&page=1` | one store's bills for one closed day, 50 a page, with lines and payments |
| `GET /changes?since=2026-02-01` | store-days whose bills were corrected after that date |

Every call needs the `X-Api-Key` header.

---

## A01 First load

**The need.** The business wants yesterday's sales in a database where it can query them.

**Set up.** `uv run world clock 2026-02-02`. Yesterday is 1-Feb.

**The task.** Write a `load` command that takes the bills of every store for every closed day you do
not have yet, and writes them to DuckDB at `WAREHOUSE_PATH`. Read `POS_API_URL` and `POS_API_KEY`
from the environment.

**Contract.**
- `bronze.pos_bills`: one row per bill, with at least `store_id`, `bill_no`, `business_date`, `status`, `version`.
- `bronze.pos_bill_lines`: one row per line, with at least `store_id`, `bill_no`, `line_no`, `item_code`, `qty`, `unit_price`, `tax_rate`.
- `training.toml` has `load = "..."`.

This lesson goes in three steps. Do not skip ahead: the check stays locked until the quiz is passed.

### Step 1. Understand the problem (plan mode, no code)

Start Claude Code and switch to plan mode (Shift+Tab until it says *plan mode*). In plan mode it can
read and call the API but cannot change a file, which is exactly right while you are still working
out what the problem is.

Ask it to help you understand, not to solve. For example:

> Read the A01 lesson and the Shop POS in `../data-pipeline-training/toyworld/api.py`. Help me
> understand the problem: who needs this, what exactly the output is, and everything that could make
> the numbers wrong. Do not propose a solution or write code.

Then keep asking until you could explain it to someone else: what is a closed day, which stores
exist on 1-Feb, how paging works, what a business day is, what bronze should keep. Call the API
yourself and look at real answers.

Write the outcome in your own words, three or four sentences, at the top of your pull request
description: what `load` produces, and how you will know it is right.

**Then take the quiz** (the *Quiz* tab, or `check quiz a01`), with Claude Code closed. Five questions
on the problem. You need all five right; you will see which ones are wrong and where to look again,
never the answer. Every attempt is recorded for your mentor, so take it when you are ready, not to
find out.

### Step 2. Choose the design (still plan mode)

Ask for the choices, not a plan:

> What design choices do I have for this `load`? For each one give me the options, with pros and
> cons. Do not choose for me.

Push back on anything you do not follow. Ask "what goes wrong with that option?" and "when would the
other one be better?". Then decide, yourself.

Write a decision record in `decisions/a01.md`, one short entry per choice:

```
## <the choice>
Options: ...
I chose: ...
Because: ...
I would change my mind if: ...
```

Last, ask Claude Code to help you turn the work into a **test list**: the smallest pieces of
behaviour, one test each, smallest first. That list is the only plan you approve. Leave plan mode.

### Step 3. Build it test-first (red, green, refactor)

`check a01` is the outer test. Run it now: it fails, because nothing is built yet. It turns green
when your last small test does.

Add pytest to your project (`uv add --dev pytest`). Then for each test on your list:

1. **Red.** "Write only this test. Run it. Show me that it fails, and why." Read the failure. Does it
   fail for the reason you expected? A test that never failed proves nothing. Commit: `red: <test>`.
2. **Green.** "Write the least code that makes it pass. Run all the tests." Read the diff. Commit:
   `green: <test>`.
3. **Refactor.** "Is there anything to tidy now, with the tests kept green?" Only if there is. Commit:
   `refactor: <what>`.

Claude Code likes to write the test and the code at once. Stop it. One step at a time is the point.

Your tests may call the Shop POS while it runs (`uv run world serve`): it answers the same way every
time for the same clock.

**Done when.**
- The quiz is passed.
- `check a01` passes.
- Your pull request has your outcome statement, `decisions/a01.md` and your test list, and its
  commits go red, green, refactor.

**Explain back.**
1. Pick one choice from your decision record. What did you not choose, and what would make you switch?
2. Which of your tests would fail if the API gave 20 bills a page instead of 50? If none would, why?
3. Show me one red commit. Why did that test fail, and was it the reason you expected?
4. Predict, then run: if you run `load` again right now, what will bronze hold?

**In real life.** Most source APIs page their results and limit what you may ask for. Bronze keeps
what the source said, as it said it, so you can always rebuild everything else. And on every real
job, most bugs come from building before the problem was understood.

---

## A02 Run it again

**The need.** Someone ran the load twice by mistake. Now Karama's sales are doubled.

**Build.** Make `load` safe to run any number of times. Ask Claude Code first for a test that runs the
load twice and fails today; then for the fix.

**Done when.** `check a02` passes.

**Explain back.**
1. Your load replaces a store-day. Why replace the whole day instead of inserting the new bills?
2. What if the program stops after deleting a day but before inserting it?

**In real life.** "Idempotent" is the word: running it again changes nothing. Every scheduled job
must be, because schedulers retry and people press buttons twice.

---

## A03 Catch up, and load on demand

**The need.** Nobody ran the load for six days. And the finance team wants 4 and 5 February loaded
again, now, because the store said the tills were wrong.

**Set up.** `uv run world advance 6`.

**Build.**
- `load` catches up: one run loads every closed day it does not have yet, and fetches nothing it already has.
- `reload --from {date_from} --to {date_to}` loads exactly that range again, whatever is already there.

**Done when.** `check a03` passes. The checker reads the API's request log, so it knows what you fetched.

**Explain back.**
1. How does `load` know which days it already has? What if that knowledge is wrong?
2. Why does the reload need to exist, if `load` already catches up?

**In real life.** Every source needs both: a scheduled "catch up from where I was" and an on-demand
"redo this range" for when the source fixes something.

---

## A04 The API misbehaves

**The need.** Real APIs fail. Some calls get `500`. When you call too fast you get `429` with a
`Retry-After` header.

**Set up.** `uv run world dial flaky 0.3` and `uv run world dial rate_limit 15`. Run your load and
watch it. `tail -f ../data-pipeline-training/.world/requests.log` shows every call. Turn the dials
back with `uv run world dial reset`.

**Build.** Your load finishes, with complete data, against a flaky and rate-limited API. Retry 500s
with a growing wait; wait as long as `Retry-After` says on 429; give up after a limit.

**Done when.** `check a04` passes.

**Explain back.**
1. Why wait longer after each failure, rather than retrying at once?
2. When should the load give up? What happens then?
3. Is a 401 worth retrying?

**In real life.** Rate limits differ per source and change without notice. A job that does not
respect them gets its key blocked.

---

## A05 Know what happened

**The need.** The store manager of Chandra says 3-Feb is missing. Was it loaded? Did it fail? When?
Nobody can tell.

**Set up.** `uv run world outage S03:2026-02-03` (and `--off` later).

**Build.** A control database: a SQLite file at `CONTROL_DB_PATH`, separate from the warehouse.
Design the two tables with Claude Code, but choose the words yourself.

- `run(run_id, started_at, finished_at, status)`: status is `running`, then `ok`, `partial` (some
  store-days failed) or `failed` (nothing could be done).
- `event(run_id, store_id, business_date, status, rows)`: one row per store-day attempted. Status is
  `ok` or `source_error`; `rows` is the number of bills loaded.

The load exits with `1` when any store-day failed, so a scheduler can tell. The next run tries the
failed store-day again, and nothing else that is already loaded.

**Done when.** `check a05` passes.

**Explain back.**
1. Why is the control database separate from the warehouse?
2. A run is `partial`. Which question does that answer, and which does it not?
3. Why record `rows`, when the bills are in the warehouse anyway?

**In real life.** This is a *control plane*: the record of what every job did. Without it, every
"is the data right?" question starts with an investigation.

---

## A06 Runs die

**The need.** Two runs started at once (one from the schedule, one by hand) and loaded the same days.
Another run was killed when the laptop slept, and its `running` status stays forever.

**Build.**
- A lease: before loading, a run takes the lease, and renews it (a heartbeat) while it works. A
  second run that finds a live lease stops at once, with exit 0.
- A lease that is not renewed for `LEASE_SECONDS` is dead. The next run marks the dead run `died`
  and takes over.

Commit before you start. If Claude Code's change makes a mess, roll it back with git and try again
with a better prompt.

**Done when.** `check a06` passes. It starts two runs at once, and pulls the plug on one with `SIGKILL`.

**Explain back.**
1. Why a lease that expires, rather than a lock that is held until the run ends?
2. Why can a dying program not mark itself `died`?
3. What goes wrong if the heartbeat is slower than `LEASE_SECONDS`?

**In real life.** Containers get killed without warning; deploys restart services in the middle of
a run. Every scheduled job needs to survive its own death.

---

## A07 Corrections arrive later

**The need.** Finance found that Bela's sales for 13-Feb changed after you loaded them. The tills
correct old bills days later, and publish a new `version` of the bill.

**Set up.** Read the `/changes` endpoint in `toyworld/api.py`. `uv run world clock 2026-02-26`.

**Build.** Each `load` also asks `/changes` for days corrected since it last asked, and reloads them.
Only move your "last asked" mark after those days are loaded.

**Done when.** `check a07` passes.

**Explain back.**
1. Why not reload the last seven days on every run instead? What would that miss?
2. Your run dies after asking `/changes` but before reloading. What must still happen next time?

**In real life.** Sources change the past: refunds, corrections, late postings. A pipeline that only
loads "new" data is quietly wrong. The question to ask of every source: how do I learn about a change?

---

## A08 Completeness

**The need.** The manager wants one view: for each store and day, is it loaded or not?

**Build.** A view `store_day_status(store_id, business_date, state)` in the control database. `state`
is `loaded` or `failed`, from the latest attempt of each store-day.

**Done when.** `check a08` passes. Then ask Claude Code to explain each clause of your SQL, and
explain it back to it in your own words.

**Explain back.**
1. A store-day failed on Monday and succeeded on Tuesday. What should the view say, and how does the SQL decide?
2. A store-day was never attempted. What does your view say? What should it say?

**In real life.** A completeness grid of source × day × state is the first thing to look at every
morning. "Missing" (never attempted) and "failed" need different fixes.

---

## A09 Rewrite with dlt (mentor-checked)

**The need.** Every new source would repeat what you wrote: paging, retries, schema, loading. A
library does that for you: [dlt](https://dlthub.com).

**Build.** Ask Claude Code to move your load to dlt, keeping your control plane and lease. Your bronze
tables may now have dlt's names; add views with the names the checker expects. `check a` must still
pass. Then learn to run and repair a dlt pipeline yourself, from a terminal:

- **How it writes.** Find where your pipeline sets the write disposition (`append`, `replace` or
  `merge`) and the primary key. Change it to `append`, run twice, and show the duplicates; change it back.
- **Its memory.** dlt keeps state (including an incremental cursor, if you use one) in the pipeline's
  working folder and in the destination. Find both. Delete the local folder and run again: what
  does dlt remember, and from where?
- **Its own commands.** `dlt pipeline --help`: show your pipeline's last load, its schema, and how
  to drop a table so it reloads from scratch.
- **A new field.** Turn on `uv run world dial shape new_field` and run. Where did the new column go?

**Done when.** `check a` passes on the dlt version. You show your mentor, in a terminal, the last load,
the state, the duplicates from `append`, and the new column. You also say what you deleted from your
own code.

**Explain back.**
1. What did dlt take over, and what did you still have to write?
2. `merge` and `replace`: which would you use for a store-day reload, and why?
3. You deleted the pipeline's local folder. What did dlt do on the next run?

**In real life.** A library like dlt handles the generic part of loading. What is specific to your
business (what counts as complete, when a day may be loaded) is still yours. When a dlt pipeline
misbehaves, its state is the first place to look.

---

## A10 On a schedule (mentor-checked)

**The need.** Loading must happen without you.

**Build.** Run `load` every few minutes with your machine's scheduler (cron, launchd or a Task
Scheduler entry), with the output going to a log file. Advance the world's clock by hand in between.

**Done when.** You show your mentor the schedule entry, a log covering three runs, and the control
tables showing them.

**Explain back.**
1. Your scheduled job starts with a different working directory and no `.env`. What breaks?
2. Where do you look when it did not run at all?

---

## A11 A skill of your own (mentor-checked)

**The need.** You have now asked Claude Code to do some things many times: "run the check and explain
the failure", "show me what this run did in the control tables". Each time you typed the same
instructions.

**Build.** Write a project skill (in `.claude/skills/<name>/SKILL.md`) for one task you repeat. Write
its instructions yourself: when to use it, the steps, and what a good answer looks like. Then use it
twice in fresh sessions and improve it once.

**Done when.** You show your mentor the skill, a session that used it, and the change you made after
the first use.

**Explain back.**
1. What does the skill know that `CLAUDE.md` does not, and why keep them apart?
2. What went wrong the first time, and what did you change?

