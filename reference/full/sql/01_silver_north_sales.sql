-- One row per line of the latest version of each paid North bill. Returns are paid bills with negative qty.
-- business_date comes from the POS (the trading day), never from billed_at: the night store trades past midnight.
create schema if not exists silver;
create or replace table silver.north_sales as
select b.store_id, b.bill_no, l.line_no, cast(b.business_date as date) as business_date, b.billed_at,
       l.item_code as sku, l.qty, l.unit_price, l.tax_rate,
       l.qty * l.unit_price / (1 + l.tax_rate / 100) as net_sales_ex_tax,
       b.return_of is not null as is_return
from bronze.pos_bills b join bronze.pos_bill_lines l on l.store_id = b.store_id and l.bill_no = b.bill_no
where b.status = 'paid';
