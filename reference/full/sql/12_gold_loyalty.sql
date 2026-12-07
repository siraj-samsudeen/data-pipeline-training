-- Grain: store_code x business_date. The business date comes from the bill, not earned_at: the night store again.
create table if not exists bronze.loyalty_transactions(txn_id varchar primary key, member_id varchar, store_id varchar,
    bill_no varchar, earned_at timestamptz, points integer, loaded_at timestamptz);
create or replace table gold.loyalty_daily as
select st.store_code, b.business_date, count(distinct t.member_id) as members, sum(t.points) as points
from bronze.loyalty_transactions t
join bronze.pos_bills b on b.store_id = t.store_id and b.bill_no = t.bill_no
join silver_cross.stores st on st.pos_store_ref = t.store_id
group by all;
