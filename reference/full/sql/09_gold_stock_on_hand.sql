-- Physical stock at the end of each day: the latest count, plus goods received after it (by received_on,
-- not posted_on: a late posting does not mean the goods were late), minus sales after it.
create or replace table gold.stock_on_hand as
with counts as (
  select plant_code as store_code, cast(item_id as integer) as item_id, cast(counted_on as date) as d, cast(qty as double) as qty
  from bronze.backoffice_stock_counts),
moves as (
  select plant_code as store_code, cast(item_id as integer) as item_id, cast(received_on as date) as d, cast(qty as double) as qty
  from bronze.backoffice_goods_receipts
  union all
  select g.store_code, i.item_id, g.business_date, -g.qty_stock_units from gold.sales_daily g join silver_cross.items i using (sku)),
grid as (
  select s.store_code, i.item_id, i.sku, c.date
  from silver_cross.stores s cross join silver_cross.items i
  join silver_cross.calendar c on c.date >= s.opened_on - 1 and c.date <= (select max(business_date) from gold.sales_daily)),
daily as (
  select g.store_code, g.item_id, g.sku, g.date, coalesce(sum(m.qty), 0) as moved
  from grid g left join moves m on m.store_code = g.store_code and m.item_id = g.item_id and m.d = g.date group by all),
cum as (select *, sum(moved) over (partition by store_code, item_id order by date) as cum_moved from daily)
select c.store_code, c.sku, c.date, round(k.qty + c.cum_moved - kc.cum_moved, 3) as qty_on_hand
from cum c
asof join counts k on k.store_code = c.store_code and k.item_id = c.item_id and k.d <= c.date
join cum kc on kc.store_code = c.store_code and kc.item_id = c.item_id and kc.date = k.d;
