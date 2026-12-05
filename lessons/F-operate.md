# F Run it

A pipeline that works once is a demo. A pipeline someone relies on needs to tell you, every morning,
whether yesterday's numbers can be trusted, and needs you to be able to fix it quickly when they
cannot. All lessons here are mentor-checked.

---

## F01 The morning readout

**The need.** Every morning, before anyone opens a report: did every load run, is every source
complete up to yesterday, and is anything odd?

**Build.** A `status` command that prints, per source (Shop POS, back office, South POS):
- the last run, its status and when it finished
- the latest business day that is complete for every store
- the store-days still failed, oldest first
- yesterday's bills per store against the same weekday last week, flagging a drop over 30%

Write the first line of the output yourself: the one-sentence answer ("All sources complete to
14-Mar" or "South POS missing 12-Mar for Silver Bay").

**Done when.** Your mentor turns a dial you do not know about, advances the clock, and your readout's
first line names the problem.

**Explain back.** Which line of your readout would you read first if you had ten seconds, and why?

---

## F02 Reconciliation

**The need.** Finance says gold's sales for Chandra on 10-Feb are ₹312 lower than the till's report.
Who is right?

**Build.** A view `gold.recon_daily(store_code, business_date, bronze_net, gold_net, difference)`
that compares gold with the sum straight from bronze. Every non-zero difference is either explained
(name the reason in a column) or a bug.

**Done when.** You show your mentor the view at a clock after corrections have arrived, with every
difference explained.

**Explain back.** Your reconciliation and your gold table share a mistake (both forgot returns). Would
the reconciliation catch it? What would?

---

## F03 Incident drill

**The need.** Something is wrong, and nobody tells you what.

**Set up.** Your mentor quietly sets one or two dials (a week-long outage for one store, a harsh rate
limit, slow responses, duplicate webhooks) and advances the clock a few days.

**Build.** Use your readout, your control tables and Claude Code to find out what happened. Write a
short incident note: what the business saw, since when, the cause, the fix, and what would have caught
it sooner.

**Done when.** Your mentor agrees with your cause, and your fix is loaded.

**Explain back.** What did you look at first, and was it the right place to start?

---

## F04 Backfill a month

**The need.** A bug in silver meant February's net sales were wrong. Fix the code, then rebuild February.

**Build.** Rebuild February from bronze (and, if bronze itself was wrong, reload it from the source
with `reload`) without stopping the scheduled loads for March. Time it.

**Done when.** You show your mentor the before and after for three store-days, and the control
tables showing that scheduled runs went on during the backfill.

**Explain back.** What stopped your backfill and the scheduled run from loading the same day at once?

---

## F05 An agreement with a source

**The need.** The South chain's IT team asks what you need from them.

**Build.** One page: which fields you rely on, what each means, when a day's orders arrive, what
happens on duplicates, how to ask for a replay, and who to call. Write it yourself; use Claude Code
only to check it against your code.

**Done when.** Your mentor, playing the South IT team, can answer every question from the page alone.

---

## F06 Claude Code at full stretch (mentor-checked)

**The need.** An incident, a backfill and a new lesson all at once. One session, one context, one
thing at a time is too slow.

**Build.**
- Use a subagent to investigate an incident (a dial your mentor set) while you keep working: give it
  a clear brief, and check its findings yourself before acting on them.
- Work on two changes at once in two git worktrees, each with its own Claude Code session, and merge both.
- Take a long session through a handover: ask for a summary of where things stand, start fresh from
  it, and check nothing was lost.

**Done when.** You show your mentor the subagent's brief and what you checked of its answer, the two
merged branches, and the handover note.

**Explain back.**
1. What did the subagent get wrong or leave out, and how did you find it?
2. Why two worktrees and not two branches in one folder?

