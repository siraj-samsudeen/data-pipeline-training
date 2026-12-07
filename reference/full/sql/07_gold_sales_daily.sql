-- Grain: store_code x business_date x sku. South items the crosswalk does not know keep their sales with sku null.
create schema if not exists gold;
create or replace table gold.sales_daily as
with north as (
  select s.store_code, n.business_date, n.sku, n.qty as qty_stock_units, n.net_sales_ex_tax
  from silver.north_sales n join silver_cross.stores s on s.pos_store_ref = n.store_id),
south as (
  select s.store_code, x.business_date, m.sku, x.qty * m.stock_units_per_sale_unit as qty_stock_units, x.net_sales_ex_tax
  from silver.south_sales x join silver_cross.stores s on s.pos_store_ref = x.rest_id
  left join silver_cross.south_item_map m using (south_item_code))
select store_code, business_date, sku, sum(qty_stock_units) as qty_stock_units, round(sum(net_sales_ex_tax), 2) as net_sales_ex_tax
from (select * from north union all select * from south) group by all;
