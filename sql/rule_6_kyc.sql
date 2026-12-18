SELECT
	m.merchant_id,
    m.kyc_status,
    t.txn_date,
    sum(t.amount) as daily_amount
from merchants m join transactions t on m.merchant_id = t.merchant_id
where t.status = 'SUCCESS' and m.kyc_status <>'APPROVED' and t.txn_date = :run_date
group by m.merchant_id,
		 m.kyc_status,
         t.txn_date
having sum(t.amount) > 15000;
    