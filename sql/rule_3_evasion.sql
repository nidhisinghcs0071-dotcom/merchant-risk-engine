with flagged as(
	select
		f.merchant_id as flagged_mid,
        m.device_id as flagged_device,
        m.pan as flagged_pan
	from merchants m join fraud_merchants f on m.merchant_id = f.merchant_id
)
select
	m.merchant_id as new_mid,
    c.flagged_mid,
    case when m.device_id = c.flagged_device then 'shared device'
         when m.pan = c.flagged_pan then 'shared PAN'
	end as matched_on
    from merchants m join flagged c on
		m.device_id = c.flagged_device
		or  m.pan = c.flagged_pan
	where not exists (
    select 1 from fraud_merchants f
    where f.merchant_id = m.merchant_id
)
                                    
    
    