# C Silver: clean one source

Bronze is what each source said. Silver is what it meant: one row per real thing, in the business's
words, with the traps taken out. From here on, you build tables with [dbt](https://www.getdbt.com)
(with `dbt-duckdb`), and the `build` command runs `dbt build`.

Set up dbt once. Its profile reads the warehouse path from the environment:

```yaml
# profiles.yml
training:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: "{{ env_var('WAREHOUSE_PATH') }}"
```

Every check in phases C to E runs all your loads and then `build`, on a fresh world.

---

## C01 North sales lines

**The need.** "Net sales" is the number everyone asks for. It means: paid bills only, the latest
version of each bill, returns taken off, and tax taken out (prices include tax).

**Set up.** Find a cancelled bill, a return and a corrected bill in bronze with Claude Code. Look at
Devi Night Mart's bills after midnight: what is their `billed_at` in IST, and what is their business date?

**Build.** `silver.north_sales`: one row per line, with `store_id`, `business_date`, `sku`, `qty`
and `net_sales_ex_tax` = qty × unit price ÷ (1 + tax rate / 100).

**Done when.** `check c01` passes.

**Explain back.**
1. A bill sold at 00:40 IST on 6-Feb at Devi Night Mart. Which business date is it, and why?
2. Why does a return not need special handling in the sum?
3. What would happen if you took the date from `billed_at` in UTC? In IST?

**In real life.** The business date is the trading day, which is not the calendar date of the timestamp.
Night shifts, time zones and late closings make this the most common silent error in sales data.

---

## C02 South sales lines

**The need.** The South orders must mean the same thing: net sales, without the cancelled ones.

**Build.** `silver.south_sales`: one row per order item, with `rest_id`, `business_date`,
`south_item_code`, `qty` and `net_sales_ex_tax`.

**Done when.** `check c02` passes.

**Explain back.**
1. `created_on` has no time zone. How do you know what it means?
2. What in your design stops a twice-delivered order from counting twice: bronze or silver?

---

## C03 Tests that guard the data (mentor-checked)

**The need.** A mistake in silver flows into every report. dbt can test a table every time it builds.

**Build.** Write the tests yourself, before asking Claude Code for anything: unique keys on both
silver tables, `not_null` on the date and amount, `accepted_values` on statuses in bronze sources.
Then break the data on purpose (insert a duplicate bill in bronze) and show the build fail.

**Done when.** You show your mentor a red `dbt build`, then a green one.

**Explain back.**
1. Which of your tests would have caught the doubled sales from A02?
2. A test fails at 2 am. Should the build stop or carry on? Who decides?

---

## C04 Say what each table is (mentor-checked)

**The need.** A new colleague cannot tell what `net_sales_ex_tax` includes.

**Build.** A `description:` for each silver model and its key columns, written by you in one or two
lines each: the grain (one row per what), and the one trap a reader must know.

**Done when.** `dbt docs generate` shows your descriptions; your mentor can answer "does net sales
include returns?" from them alone.

---

## C05 Build only what changed (mentor-checked)

**The need.** `dbt build` rebuilds everything, every time. With three months of data that is fine;
with three years it is not.

**Build.**
- Make `silver.north_sales` an incremental model. Choose what it rebuilds on each run, and make sure a
  corrected old day is rebuilt (look ahead to E05).
- Build part of the project with `--select`: one model, one model and everything after it
  (`silver.north_sales+`), and only the models whose code changed (`state:modified`, against a saved
  manifest).
- Break a model on purpose, run the build, and find the failure in `target/run_results.json` with
  Claude Code, without reading the console.

**Done when.** `check c01` and `check e05` still pass on the incremental model. You show your mentor
the three `--select` runs and the failure found in `run_results.json`.

**Explain back.**
1. What does your incremental model rebuild, and how does it learn about a correction to an old day?
2. When must you run a full refresh anyway?

---

## C06 Is the source fresh? (mentor-checked)

**The need.** The build ran, every test passed, and the report showed last Tuesday's sales as
yesterday's. The source had stopped loading three days ago.

**Build.** Declare your bronze tables as dbt sources with a freshness rule on their load time (warn
after one day, error after two). Run `dbt source freshness`. Stop the Shop POS loads for three days
(advance the clock without loading) and show the error.

**Done when.** You show your mentor a passing freshness run and a failing one.

**Explain back.** Freshness of what: when the data was loaded, or the latest business date in it?
Which one tells the business what it needs to know?

