# D Conform: make sources agree

The North and South tills use different store codes and item codes, and sell rice differently. In
this phase you build the shared tables that let one question span both: stores, items, a calendar,
and one sales table.

---

## D01 One store list

**The need.** Store S01 on the Shop POS, 770101 on the South POS, plant 1001 in the back office:
three systems, three codes. Reports need one.

**Build.** `silver_cross.stores` from the stores file: one row per store, keyed by `store_code` (the
back office plant code), with `short_code`, `region` and `pos_store_ref` (that store's code on its till system).

**Done when.** `check d01` passes.

**Explain back.** Why key by the back office's code and not a till's code?

---

## D02 The item crosswalk

**The need.** The South POS has its own item codes (`B-0001`) and sells rice and dal loose, by the
kilo, while the back office stocks them in packs. A crosswalk file maps South codes to SKUs, with
`stock_units_per_sale_unit`. It is incomplete.

**Set up.** With Claude Code, find South items that sold but have no crosswalk row. Look at their names.

**Build.**
- `silver_cross.south_item_map` from the crosswalk file.
- A view `silver_cross.unmatched_south_items(south_item_code, ...)`: every South code that sold and
  has no crosswalk row, with its sales, for someone in merchandising to fix.

**Done when.** `check d02` passes.

**Explain back.**
1. A customer buys 2.5 kg of loose Sona Masoori; the back office stocks 1 kg packs. How many stock units is that?
2. Some unmatched items are a local bakery's. Others are ordinary items someone forgot to map. How can you tell?

**In real life.** Every merger, new supplier or new till system brings a crosswalk, and it is never
complete. The unmatched list is a product: someone must own it and work it down.

---

## D03 Items and their hierarchy

**The need.** Reports group sales by department and division. The hierarchy file is missing the
festive category.

**Build.** `silver_cross.items`: every back office item with its `category_code`, `department` and
`division`. Items whose category is not in the hierarchy get `Unmapped`, and are never dropped.

**Done when.** `check d03` passes.

**Explain back.** Why `Unmapped` rather than leaving them out, or null?

---

## D04 The financial calendar

**The need.** The financial year starts on 1 April and is named by the year it ends in: 1-Apr-2026
starts FY27. Reports need fiscal months and readable labels.

**Build.** `silver_cross.calendar(date, fiscal_year, fiscal_month_no, month_label)` from
1-Jan-2026 to 31-Mar-2027. `month_label` looks like `Apr'26`.

**Done when.** `check d04` passes.

**Explain back.** Why generate a calendar table instead of computing the fiscal year in each report?

---

## D05 One sales table

**The need.** "Sales by store by day, both chains, in stock units." One table, one grain.

**Build.** `gold.sales_daily(store_code, business_date, sku, qty_stock_units, net_sales_ex_tax)`:
one row per store, day and SKU. South sales of unmatched items keep their rupees with `sku` null:
the total must still be right.

**Done when.** `check d05` passes. It also tests the grain: one row per store, day and SKU.

**Explain back.**
1. Why must the unmatched South sales stay in the table?
2. Write the grain of this table in one sentence. Which dbt test enforces it?

---

## D06 History (mentor-checked)

**The need.** On 1 April merchandising moved three items to new categories (Buttermilk, Ghee, Rusk).
The back office overwrote the rows. Now March's sales by department have changed, and finance's March
report no longer matches.

**Set up.** `uv run world clock 2026-04-03`, load the back office, and compare March's sales by
department before and after.

**Build.** Keep the history of `silver_cross.items` with a dbt snapshot. Then give reports both views,
and let each report say which it uses:
- "as it was": March sales under March's categories
- "as it is now": all sales under today's categories

**Done when.** You show your mentor March sales by department both ways, and where the three items differ.

**Explain back.**
1. Which view does a finance report want? A buyer planning next month?
2. The snapshot only knows what it saw. What happens if it did not run on 1 April?

