# B Other kinds of source

Not every source is an API you pull from. In this phase you meet three more shapes: a database you
copy, a system that pushes to you, and files people keep by hand. Each one breaks a different
assumption from phase A.

---

## B01 A database source

**The need.** Prices, costs, goods receipts and stock counts live in the back office: a database
(`BACKOFFICE_DB_PATH`, SQLite here). It has no API. Rows change in place, and each row has an
`updated_at`.

**Set up.** Look at the tables with Claude Code first: `plants`, `items`, `item_costs`,
`purchase_orders`, `goods_receipts`, `stock_counts`. Ask it which tables change and how you could tell.
`uv run world advance` refreshes the back office to the new day.

**Build.** A `load_backoffice` command that copies these tables into `bronze.backoffice_<table>`,
taking only rows whose `updated_at` is newer than the last copy. Ask Claude Code for two designs
(copy everything each time, or copy only changes) and their trade-offs before choosing.

**Contract.** `bronze.backoffice_plants`, `_items`, `_item_costs`, `_goods_receipts`,
`_stock_counts`, with the back office's column names. Each matches the back office exactly after a load.

**Done when.** `check b01` passes.

**Explain back.**
1. An item's price changed. Without the right key, what would bronze hold?
2. Why is `updated_at` enough to find changed rows here? When would it not be?

**In real life.** Copying a database by "changed since" is the most common pattern, and it quietly
fails when a source updates a row without touching its timestamp. Ask before you trust it.

---

## B02 Rows that disappear

**The need.** A buyer cancels a purchase order and the back office deletes it. Your bronze still
says it is open, so the "open orders" report is wrong.

**Build.** Find deleted purchase orders by comparing keys, and mark them with `deleted_at` in
`bronze.backoffice_purchase_orders`. Never delete them from bronze.

**Done when.** `check b02` passes. It runs your copy every day for ten days.

**Explain back.**
1. Why can "changed since" never find a deleted row?
2. Why keep the row in bronze with `deleted_at`, instead of deleting it?
3. Comparing every key is slow on a big table. What would you ask the source's owners for instead?

**In real life.** Hard deletes are the classic way a copy drifts from its source. Change data
capture (reading the database's own change log) is the full answer; key comparison is the simple one.

---

## B03 A source that pushes

**The need.** The South chain's tills do not wait to be asked: they send every order to a web
address (a webhook) after the day closes. If nobody answers, they try three times and give up.
Sometimes they send the same order twice.

**Set up.** Read `toyworld/exports.py` to see what one delivery looks like. Then:
`uv run world south-url http://127.0.0.1:8800/`, start your receiver, and
`uv run world clock 2026-03-06`. Turn on duplicates: `uv run world dial duplicates 0.1`.

**Build.** Two commands:
- `receive`: listens on `SOUTH_PORT`, writes each delivery to a file under `LANDING_DIR`, and only
  then answers `200`. It never opens the warehouse.
- `load_south`: reads the landed files into `bronze.south_orders`, one row per order
  (`rest_id`, `order_id`, `status`, and the rest), however many times it was delivered.

**Done when.** `check b03` passes.

**Explain back.**
1. Why must the receiver write the delivery to disk before answering `200`?
2. Why does the receiver not write to DuckDB directly? (Try it: run a load while the receiver holds the warehouse.)
3. What do you lose if your receiver is down for an hour, and how would you get it back?

**In real life.** Push sources (webhooks, event streams) turn the problem around: you cannot ask
again, so receiving must be simple, fast and durable, and everything clever happens later.

---

## B04 Files people keep (mentor-checked)

**The need.** Some facts live in spreadsheets: the store list, the merchandise hierarchy, the South
item crosswalk, the monthly sales targets. They are in `BUSINESS_FILES_DIR`.

**Build.** Look at each file with Claude Code, and write down for each: who would own it, how often
it changes, and one mistake in it you can find (there is at least one).

**Done when.** You show your mentor the four notes. You will load these files in phase C.

**Explain back.**
1. Which of these files should become a table in a proper system one day, and why?
2. What happens to your reports when someone renames a column in the targets file?

**In real life.** Hand-kept files are sources too. They need an owner, a fixed shape and a check,
or they break reports silently.

---

## B05 The webhook was down (mentor-checked)

**The need.** Your receiver was stopped for a day. The South POS gave up on that day's orders.

**Set up.** Stop your receiver, `uv run world advance`, start it again.

**Build.** Find the gap from your own data (not from the world), then ask the South POS to send it
again: `uv run world clock <the missing day>` rewinds what it has delivered, and
`uv run world clock <today>` delivers everything from the missing day on. Days you already had
arrive a second time. Load them all, and show that no order is stored twice.

**Done when.** You show your mentor how you found the gap, and the counts before and after.

**Explain back.**
1. How did you know a day was missing, when nothing failed in your own pipeline?
2. Why does duplicate-safe loading make the replay safe?

---

## B06 The source changes shape

**The need.** Nobody told you, but the Shop POS changed what it sends. One week it adds a field;
another it sends numbers as text; another it renames `unit_price` to `rate`. The first two should not
bother you. The third must not load blank prices into bronze.

**Set up.** `uv run world dial shape new_field`, then `string_numbers`, then `renamed`. Call `/bills`
for each and compare with Claude Code. `uv run world dial shape ""` puts it back.

**Build.** Your load accepts fields it does not know, reads numbers sent as text, and refuses a day
whose bills lack a field you rely on. A refused day is an event with status `schema_error`; the run
is `partial`; nothing of that day is written. When the shape comes back, the next run catches up.

**Done when.** `check b06` passes.

**Explain back.**
1. Why is a new field harmless but a missing one not?
2. You could have mapped `rate` to `unit_price` and carried on. When is that right, and who decides?
3. How would you have noticed if your load had quietly stored blanks?

**In real life.** Sources change without notice. A load that fails loudly on a missing field is
annoying once; a load that stores blanks is wrong for weeks before anyone notices.

---

## B07 Personal data

**The need.** The Shop POS now sends the customer's phone number on a bill (turn on
`uv run world dial shape new_field`). Marketing wants to count repeat customers. Nobody needs the number.

**Build.** Never store the phone number. Store a `customer_key` in `bronze.pos_bills` instead: the same
key every time for the same number, different keys for different numbers, empty when the bill has no
number. Make it a salted hash, with the salt in an environment variable (`CUSTOMER_KEY_SALT`) and
never in git.

**Done when.** `check b07` passes. It searches every text column in your warehouse for the numbers.

**Explain back.**
1. Why a salted hash, not a plain one? What could someone do with a plain one?
2. Your logs printed a bill while debugging. Where else might the number now be?
3. Who should be allowed to decide that a new field may be stored?

**In real life.** Personal data arrives in sources by accident: a new field, a free-text note. The
safe default is to drop it at the door and ask.

