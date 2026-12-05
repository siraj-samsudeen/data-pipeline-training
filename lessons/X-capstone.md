# X Capstone

One more source, end to end, on your own. No lesson text tells you how; only what the business needs
and the contract the checker reads. Plan it, build it with Claude Code, check it, and present it.

---

## X01 Loyalty points

**The need.** The chain started a loyalty program on the North tills. Marketing wants, per store and
day, how many members earned points, and how many points they earned.

**The source.** The Shop POS has a new endpoint (see `toyworld/api.py`):
`GET /loyalty/transactions?cursor=...&limit=200`. It returns transactions oldest first, and a
`next_cursor` to carry on from. `has_more` false means you are up to date.

**Contract.**
- `training.toml` has `load_loyalty = "..."`. It may run any number of times.
- It carries on from where it stopped: it never starts from the beginning again once it has a cursor.
- `gold.loyalty_daily(store_code, business_date, members, points)`, one row per store and business day.

**Done when.** `check x01` passes, and you present to your mentor in ten minutes: what the source does,
how your load survives being killed halfway, one thing you got wrong first, and what you would do
next. Then the mentor turns one dial of their choice and you show what your pipeline does.

**Explain back.**
1. Your load was killed after fetching a page but before saving its cursor. What happens next run?
2. Which business date does a point earned at 00:40 at Devi Night Mart belong to?
3. What would you monitor for this source, and what would make you call the program's IT team?
