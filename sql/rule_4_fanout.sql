with cte as(
select
	instrument_id,
    txn_date,
    count(distinct merchant_id) as merchant_count,
    sum(amount) as total_amount
from transactions
where txn_type = 'CARD' and status = 'SUCCESS' and txn_date = :run_date
group by  instrument_id,
		  txn_date
having count(distinct merchant_id) > 2 and sum(amount) > 15000
)
SELECT
    t.merchant_id,
    t.txn_date,
    t.txn_id,
    c.instrument_id,
    t.amount
from cte c join transactions t on c.instrument_id = t.instrument_id
and c.txn_date = t.txn_date
where t.status = 'SUCCESS' and t.txn_type = 'CARD'