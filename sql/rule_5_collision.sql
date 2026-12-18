with dup_pans as(
	select
    pan,
    group_concat(merchant_id order by onboarding_date separator ', ') as merchant_ids,
    count(*) as merchant_count
from merchants
group by pan
having count(*) > 1
)
select
	m.merchant_id, m.pan,
    d.merchant_count,d.merchant_ids
from merchants m
join dup_pans d on m.pan = d.pan
order by m.pan, m.onboarding_date;

	