-- Targets are keyed by store name as the business types it; the alias catches the known misspelling.
create or replace table gold.sales_vs_target as
with alias as (select * from (values ('Devi Nite Mart', 'Devi Night Mart')) t(typed, store_name)),
t as (select cast(month as varchar) as month, coalesce(a.store_name, t.store_name) as store_name,
             cast(target_sales_ex_tax as double) as target
      from read_csv('{files}/sales_targets.csv', all_varchar = true) t left join alias a on a.typed = t.store_name),
s as (select strftime(business_date, '%Y-%m') as month, store_code, sum(net_sales_ex_tax) as net_sales_ex_tax
      from gold.sales_daily group by all)
select t.month, st.store_code, round(coalesce(s.net_sales_ex_tax, 0), 2) as net_sales_ex_tax, t.target
from t join silver_cross.stores st using (store_name) left join s on s.month = t.month and s.store_code = st.store_code;
