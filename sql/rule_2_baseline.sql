-- Rule 2
-- Goal : The goal, in plain words: find merchants whose takings today are far above what's normal for them.
with daily_amount as(
select
	merchant_id,
    txn_date,
    sum(amount) as total_daily_amount
from transactions
where status = 'SUCCESS'
group by merchant_id,txn_date
),
active_days as(
SELECT
	merchant_id,
    total_daily_amount,
    txn_date,
    row_number() over(partition by merchant_id order by total_daily_amount) as rn,
    count(*) over(partition by merchant_id) as active_days_count
from daily_amount
where txn_date < :run_date
),
median as(
	SELECT
		merchant_id,
        avg(total_daily_amount) as median_day_total
	from active_days
    where rn in (floor((active_days_count+1)/2),ceil((active_days_count+1)/2))
    group by merchant_id
    having max(active_days_count) >= 30
),
today as (
    select merchant_id,txn_date, total_daily_amount as today_total
    from daily_amount
    where txn_date = :run_date
)
select
	t.merchant_id,
    t.txn_date,
    m.median_day_total,
    t.today_total
from today t join median m on t.merchant_id = m.merchant_id
where t.today_total > m.median_day_total * 10
  and t.today_total > 50000;