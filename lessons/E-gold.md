# E Gold: answer the business

Gold tables answer questions people actually ask. Each one has a grain, a measure rule, and a trap.
All the checks here compare your numbers with what really happened in the shops.

---

## E01 Sales against target

**The need.** "Are we on target this month?" The targets file is keyed by store name, as people type
it. One store is spelt differently.

**Build.** `gold.sales_vs_target(month, store_code, net_sales_ex_tax, target)`, `month` as `YYYY-MM`,
one row per store and month in the targets file.

**Done when.** `check e01` passes.

**Explain back.** Where did you put the fix for the misspelt name, and why there? Who should fix it for good?

---

## E02 Stock on hand

**The need.** "How much rice is on the shelf at Karama?" The back office counts stock every Sunday.
Between counts, goods arrive and sales go out.

**Set up.** Look at `goods_receipts`: compare `received_on` and `posted_on`. Some receipts are posted
days after the goods arrived.

**Build.** `gold.stock_on_hand(store_code, sku, date, qty_on_hand)`: end-of-day stock = the latest
count, plus receipts received after it, minus sales (returns add back) after it.

**Done when.** `check e02` passes. It compares with the real shelves for days whose receipts are all posted.

**Explain back.**
1. Why `received_on` and not `posted_on`? What did the store's "book stock" show on a late-posting day?
2. Why are the last few days still uncertain?
3. A count found two fewer packs than expected. Where does that difference go?

---

## E03 Stock-outs

**The need.** "How often are we out of stock?" Empty shelves lose sales quietly.

**Build.** `gold.availability_daily(store_code, date, items_ranged, items_out_of_stock)`, where an
item is out of stock when its end-of-day stock is zero or less.

**Done when.** `check e03` passes. Then find the week with the most stock-outs and ask: what happened?
(Look at the gap between order and receipt.)

**Explain back.** Why does end-of-day stock understate stock-outs? What would measure them better?

---

## E04 Margin

**The need.** "What did we earn on those sales?" Costs changed on 1-Mar and 5-Apr.

**Build.** `gold.margin_monthly(month, store_code, net_sales_ex_tax, cost_of_sales, gross_margin)`,
with each sale costed at the cost valid on its business date.

**Done when.** `check e04` passes. Ask Claude Code to prove one store-month's margin by another route
(a different query) before you trust it.

**Explain back.** Why must February's margin not change when March's costs arrive?

---

## E05 Corrections reach gold

**The need.** The till corrected a bill twelve days later. Gold must show it.

**Build.** Nothing new, perhaps. If your gold tables rebuild fully, corrections flow through. If you
made them incremental (rebuilding only recent days), make sure a corrected old day is rebuilt too:
rebuild by the store-days that changed, not by "the last N days".

**Done when.** `check e05` passes.

**Explain back.** An incremental model rebuilds the last 7 days. Which corrections does it miss, and
how would anyone notice?

**In real life.** "Look back N days" is the usual shortcut. It is wrong whenever a source corrects
something older than N, and nobody notices until the numbers stop matching finance.

---

## E06 A one-page report (mentor-checked)

**The need.** The area manager wants one page every Monday: are we on target, where are we losing
sales to stock-outs, which stores' margins moved.

**Build.** A single HTML page from your gold tables. Rules:
- Answer first: the headline conclusion at the top, then three or four findings, each with its rupee
  impact, then the detail.
- Money in Indian style: `₹12,34,567`; summaries in lakh and crore (`₹2.48 L`, `₹1.74 Cr`); never
  "million" or "K".
- Dates as `15-Feb-2026`; months as `Feb'26`.
- Colour only where it means something (red for a problem).

**Done when.** Your mentor reads the page in one minute and can say what to do.

**Explain back.** Which number on your page would you check first if someone said it was wrong?
