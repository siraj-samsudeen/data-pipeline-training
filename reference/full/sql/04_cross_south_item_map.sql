create or replace table silver_cross.south_item_map as
select south_item_code, south_item_name, sku, sale_unit, cast(stock_units_per_sale_unit as double) as stock_units_per_sale_unit
from read_csv('{files}/south_item_crosswalk.csv', all_varchar = true);

-- What the South sells that the crosswalk does not cover: the list someone in merchandising must fix.
create or replace view silver_cross.unmatched_south_items as
select s.south_item_code, count(*) as lines, round(sum(s.net_sales_ex_tax), 2) as net_sales_ex_tax
from silver.south_sales s left join silver_cross.south_item_map m using (south_item_code)
where m.sku is null group by 1;
