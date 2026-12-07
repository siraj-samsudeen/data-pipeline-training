-- One row per item of each successful South order (deduplicated in bronze). created_on is IST wall-clock time;
-- South stores close by 22:00, so its date is the trading day.
create or replace table silver.south_sales as
select o.rest_id, o.order_id, o.created_on, cast(o.created_on as date) as business_date,
       i.itemcode as south_item_code, i.quantity as qty, i.price as unit_price, i.tax_percent as tax_rate,
       i.quantity * i.price / (1 + i.tax_percent / 100) as net_sales_ex_tax
from bronze.south_orders o,
     unnest(from_json(o.items, '[{"itemcode":"VARCHAR","name":"VARCHAR","quantity":"DOUBLE","price":"DOUBLE","tax_percent":"DOUBLE"}]')) as t(i)
where o.status = 'Success';
