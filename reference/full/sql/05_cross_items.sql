-- Items whose category is missing from the hierarchy land in 'Unmapped', never dropped.
create or replace table silver_cross.items as
select i.sku, i.item_name, i.category_code, coalesce(h.category, i.category_code) as category,
       coalesce(h.department, 'Unmapped') as department, coalesce(h.division, 'Unmapped') as division,
       i.stock_uom, cast(i.item_id as integer) as item_id
from bronze.backoffice_items i left join read_csv('{files}/merchandise_hierarchy.csv', all_varchar = true) h using (category_code)
where i.deleted_at is null;
