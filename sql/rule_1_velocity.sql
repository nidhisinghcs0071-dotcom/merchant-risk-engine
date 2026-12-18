-- Rule 1 — Card velocity
-- One card used repeatedly at the same merchant in a single day.
-- The credit-card-to-cash pattern: a merchant running their own card
-- through their own soft-POS terminal to convert credit limit into cash.
-- Flags: same card + same merchant + same day, more than one transaction,
-- day total above the ₹15,000 per-customer limit.

SELECT
	instrument_id,
    txn_date,
    merchant_id,
    count(*) as count_of_transaction,
    sum(amount) as total_amount
from transactions
where status = 'SUCCESS' and txn_type = 'CARD' and txn_date = :run_date       
group by instrument_id,
    txn_date,
    merchant_id
having count(*) > 1 and sum(amount) > 15000