create schema if not exists silver_cross;
create or replace table silver_cross.stores as
select cast(plant_code as varchar) as store_code, short_code, store_name, region, pos_system,
       cast(pos_store_ref as varchar) as pos_store_ref, cast(opened_on as date) as opened_on
from read_csv('{files}/stores.csv', all_varchar = true);
