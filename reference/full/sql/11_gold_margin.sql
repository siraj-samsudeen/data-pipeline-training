-- Cost is the item's cost on the day of the sale, not today's cost.
create or replace table gold.margin_monthly as
with costs as (select cast(item_id as integer) as item_id, cast(valid_from as date) as valid_from, cast(cost as double) as cost
               from bronze.backoffice_item_costs),
s as (select g.*, i.item_id from gold.sales_daily g join silver_cross.items i using (sku)),
c as (select s.*, k.cost from s asof join costs k on k.item_id = s.item_id and k.valid_from <= s.business_date)
select strftime(business_date, '%Y-%m') as month, store_code, round(sum(net_sales_ex_tax), 2) as net_sales_ex_tax,
       round(sum(qty_stock_units * cost), 2) as cost_of_sales,
       round(sum(net_sales_ex_tax) - sum(qty_stock_units * cost), 2) as gross_margin
from c group by all;
