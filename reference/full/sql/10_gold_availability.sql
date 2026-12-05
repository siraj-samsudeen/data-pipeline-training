create or replace table gold.availability_daily as
select store_code, date, count(*) as items_ranged, count(*) filter (where qty_on_hand <= 0) as items_out_of_stock
from gold.stock_on_hand group by all;
