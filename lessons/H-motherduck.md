# H MotherDuck

[MotherDuck](https://motherduck.com) runs DuckDB as a cloud service. Your SQL barely changes; how you
organise databases, who writes and who reads, does. Lessons H01 to H05 run on your laptop with plain
DuckDB files, imitating MotherDuck's rules. H06 and H07 use a free MotherDuck account. All are
mentor-checked.

---

## H01 One database per source and layer

**The need.** One warehouse file means one writer at a time, one set of permissions and one thing to
break. In the cloud, each layer of each source is better as its own database.

**Build.** Split your warehouse into separate DuckDB files: `bronze_pos`, `bronze_backoffice`,
`bronze_south`, `silver_pos`, `silver_south`, `silver_cross`, `gold`. Each load writes only its own
bronze database. dbt attaches them all (`attach:` in the dbt-duckdb profile) and writes silver and gold.

**Done when.** All your loads and `build` run, and each file holds only its own layer.

**Explain back.**
1. Which job writes which database? Draw it.
2. Who would you let read `bronze_south`? `gold`?

---

## H02 One writer per database

**The need.** Two jobs writing the same DuckDB database at once fail with a lock error.

**Build.** Show it: run two loads that write the same file at once and capture the error. Then show
the split from H01 letting the three loads run at the same time. Write down, for each database, the
one job that may write it.

**Done when.** You show both runs to your mentor.

**Explain back.** dbt reads bronze while a load writes it. What does dbt see?

---

## H03 Readers get a share

**The need.** Business users should read gold, never write it, and never see bronze.

**Build.** Imitate a share: a script copies `gold` to `gold_share.duckdb`, and a "reader" script
attaches it `READ_ONLY` and runs a report. Show the reader cannot write, and that it sees the copy as
of the last refresh, not the live gold.

**Done when.** You show the read-only error, and a number that differs between gold and the share
until you refresh it.

**Explain back.** Why might a reader's numbers lag behind yours, and how would they know?

---

## H04 Views break across databases

**The need.** You made `gold.sales_report` a view over `silver_cross.items`. It works for you. A
reader who attached only gold gets an error.

**Build.** Reproduce it: a view in `gold` that reads `silver_cross`, and a reader that attaches only
`gold`. Then fix it the way that works for every reader: gold holds tables, built by dbt, not views
into other databases.

**Done when.** You show the error, then the fix.

**Explain back.** A view stores a query, not data. Whose attachments does that query use when it runs?

---

## H05 Let the server do the work

**The need.** In the cloud, rows that come back to your machine cross the internet. A query that
pulls a million rows into Python to sum them is slow and costs money.

**Build.** Compute one gold number two ways: pull the rows into Python and sum there, and run one SQL
`select ... group by`. Count the rows each moves. Note that a temporary table you create lives on
your machine, so filling it from a cloud table downloads it.

**Done when.** You show both, with row counts and times.

**Explain back.** Name one query you wrote in this course that would be slow against a cloud database, and fix it.

---

## H06 Move to MotherDuck

**The need.** Move the warehouse to the cloud.

**Build.** With a free MotherDuck account:
- Keep the token in an environment variable (`MOTHERDUCK_TOKEN`), never in code or git.
- Connect with `md:` and check who you are first: `select current_user()`.
- Create each database explicitly (`create database if not exists bronze_pos`). Then make your jobs
  refuse to write to a database that does not exist, as in G09: a misspelt name must fail, never
  quietly give you a new empty database.
- Point dlt at MotherDuck (its `motherduck` destination) and dbt at `md:` databases.
- Run every load and `build`.

**Done when.** Your gold tables in MotherDuck match the ones on your laptop for the same world clock.

**Explain back.** What is the first statement you run in a new session, and why?

---

## H07 What changed (write-up)

**The need.** Your mentor asks: what is different now that the warehouse is in the cloud?

**Build.** One page, in your words: who may write each database, who may read it, what costs money,
what got slower or faster, and what can now fail that could not before. Check each claim against
MotherDuck's documentation with Claude Code, and mark anything you could not confirm.

**Done when.** Your mentor finds no claim you cannot back up.
