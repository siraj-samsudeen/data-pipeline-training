-- The financial year starts on 1 April: 1-Apr-2026 is the first day of FY27.
create or replace table silver_cross.calendar as
select cast(d as date) as date,
       'FY' || lpad(cast((year(d) + case when month(d) >= 4 then 1 else 0 end) % 100 as varchar), 2, '0') as fiscal_year,
       (month(d) + 8) % 12 + 1 as fiscal_month_no,
       strftime(d, '%b''%y') as month_label
from generate_series(date '2026-01-01', date '2027-03-31', interval 1 day) t(d);
