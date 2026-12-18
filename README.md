# Merchant Risk Engine

A rule-based fraud detection engine for a soft-POS merchant portfolio: merchants use their
own phone as a card machine instead of buying a POS terminal, so onboarding is cheap and the
merchant base is mostly small businesses with low ticket sizes.

That model creates risk the payment data can see. This engine runs once a day, applies six
rules to one day's transactions, and produces an Excel report that three different teams act on.

The data here is generated, not real. The rule logic mirrors a production engine I built and
ran at work; thresholds and business rules have been changed and no employer data is used.

---

## The problem

Three fraud patterns showed up as merchant volume grew:

1. **Signup abuse** — merchants onboard to claim a small signup transaction, then disappear.
2. **Forced onboarding** — merchants added by sales staff who never transact.
3. **Credit-limit cashing** — the serious one. A merchant runs their own credit card through
   their own soft-POS terminal to turn credit limit into cash, sometimes across several
   merchant accounts they control.

Pattern 3 is what most of the rules target, directly or indirectly.

---

## How it works

```
MySQL  ──►  SQL (one file per rule)  ──►  pandas (combine, evidence)  ──►  Excel report
```

- **MySQL** holds transactions, merchants, a list of previously flagged merchants, and a
  pre-aggregated merchant × day table.
- **SQL** does the filtering and aggregation, close to the data.
- **pandas** stacks the rule outputs, builds a plain-English reason for every flag, and
  groups by merchant.
- **Excel** is the deliverable, because the people who act on it work in Excel.

The run date is passed into the SQL as a bind parameter, so the same code runs for any day
and the report file carries the date it was produced for.

### Tables

| Table | Rows | What it holds |
|---|---|---|
| `transactions` | 270,477 | txn_id, merchant_id, txn_date, amount, txn_type (CARD/QR), instrument_id, status |
| `merchants` | 542 | merchant_id, names, PAN, device_id, onboarding_date, KYC/KYB status, pincode |
| `fraud_merchants` | 20 | merchants flagged before the observation window opened |
| `daily_totals` | ~45,000 | merchant × day totals, pre-aggregated and indexed |

Window: 2024-04-02 to 2024-06-30.

---

## The six rules

| # | Rule | What it looks for |
|---|---|---|
| 1 | Card velocity | The same card used more than once at the same merchant in one day, above the per-customer limit |
| 2 | Baseline break | A merchant's day total far above their own median day, with at least 30 days of history |
| 3 | Evasion | A new merchant sharing a device or PAN with a merchant already flagged |
| 4 | Card fan-out | One card used at three or more merchants in a single day |
| 5 | PAN collision | One PAN registered across multiple merchant accounts |
| 6 | KYC gate | A merchant transacting above the daily limit while KYC is not approved |

Rules 1, 2, 4 and 6 are about behaviour on a given day, so they take the run date.
Rules 3 and 5 check account facts — a shared PAN is true every day — so they take no date.
All six run daily.

---

## Output: three sheets, three owners

| Sheet | Grain | Who acts on it | Action |
|---|---|---|---|
| Summary | one row per merchant | Risk / Ops | review the merchant |
| Details | one row per violation | Risk / Ops | see exactly why it was flagged |
| Settlement_Hold | one row per transaction | Finance | exclude those transaction IDs from the settlement file |

Rule 4 is the reason the third sheet exists. If one card is used at several merchants in a
day, the card is the problem, not the merchants — the card may be stolen and the merchants
may be victims. So the transactions are held out of settlement while the merchants are left
alone. Flagging a merchant and holding a payment are different decisions with different owners.

Every row in Details carries a readable reason:

```
Card 413XXXXXXXXX5163 used 3 times at same merchant, ₹16,563.24 on 2024-06-17
₹55,761.93 on 2024-06-17 is 11.45 times this merchant's median day (₹4,867.94)
Match found: shared device with previously flagged merchant M00016
PAN CZTUK9792C shared by 2 merchants: M00606, M00607
KYC PENDING, but took ₹15,834.81 on 2024-04-24 (limit ₹15,000)
```

An ops person should not have to read sixteen columns to understand one flag.

---

## Design decisions

**Median, not average or max.** Rule 2 compares a day against the merchant's own baseline.
An average is dragged up by the fraud day itself; a max means one lucky day sets the bar.
The median is stable.

**Thresholds are a business decision, not a statistical one.** The first version used max at
5× and flagged 18 innocent merchants — unusable for a small ops team. Switching to median,
raising the multiplier to 10× and requiring 30 days of history cut that to 4 false positives
while still catching every planted case. Beyond 10× the curve turns: 12× loses real fraud for
only two fewer false positives. The binding constraint was how many cases a small team can
review in a day.

**A flat limit and a behavioural baseline do different jobs.** The flat limit catches policy
breaches. The baseline catches anomalies. A merchant at just under the limit every single day
is within policy and obviously abnormal; a busy restaurant over the limit is normal.

**Rule 6 is different in kind.** Rules 1–5 detect behaviour that looks like fraud. Rule 6
detects a policy breach — every flag is real, even when the merchant is honest. So it is
never loosened to reduce flag volume.

**Pre-aggregate once, reuse many times.** Testing rule 2 across 90 dates re-aggregated the
full transaction table every time. Building an indexed merchant × day table once turned that
into a fast lookup. A view would not have helped: a view re-runs its query on every call.

---

## Power BI dashboard

`BI_dashboard.pbix` is a one-page portfolio overview built on the same generated data
(2 Apr – 30 Jun 2024), for a risk or operations manager.

![Merchant portfolio dashboard](dashboard_page1.png)

- **Model:** a star schema. `transactions` is the fact table (one row per payment), with
  `merchants` and a DAX `Calendar` table as lookups, linked one-to-many with single-direction
  filtering. Column types and row counts were checked in Power Query against the source CSVs.
- **Measures (DAX):** successful volume, transaction count, success rate, active merchants,
  and the share of settled volume going to merchants whose KYC is not approved.
- **Visuals:** KPI cards, daily volume trend, volume by payment type and by KYC status, and a
  month slicer that filters the whole page.

**What it shows:** ₹20.04 crore settled at a 97.01% success rate. 13.63% of that volume
(₹2.73 crore) went to merchants with pending or rejected KYC, and the share holds at about
13.5% every month, so it is a standing compliance risk rather than a one-off. Volume peaked on
17 Jun 2024, the date the fraud engine's sample run flagged 40 merchants.

![Risk flags page](dashboard_page2.png)

**Page 2 (Risk flags):** the 17 Jun 2024 run flagged 40 merchants from 44 violations. 4 merchants broke two rules (evasion and PAN collision), and finance holds 6 payments (₹40,712.61) made by one card at 4 merchants.

---

## Running it

Requires MySQL, Python 3.11, pandas, SQLAlchemy, PyMySQL, xlsxwriter.

```bash
python generate_data.py      # base transactions and merchants (seed 42)
python add_patterns.py       # plants the fraud patterns (seed 99)
```

Load the CSVs into MySQL, then open `fraud_engine.ipynb`, set `RUN_DATE`, and run all cells.
The report is written to `reports/fraud_report_<RUN_DATE>.xlsx`.

Generated CSVs are not committed — both scripts are seeded, so the same data is reproducible.
One sample report is committed so the output can be seen without running anything.

---

## Known limits and what I would do next

- Rules 3 and 5 return the same matches every day, because a shared PAN stays shared. Ops
  would stop reading them. The fix is to report only new matches since the last run.
- Confirmed fraud should feed back into the flagged list, but only after a human review.
  Automatically promoting a flag would let one false positive spread through rule 3 to every
  linked account.
- Rule 2 drops merchants with no history, so a merchant who commits fraud in their first
  month is invisible to it. That case needs its own rule.
- Rule 2 does not yet read from the pre-aggregated daily totals table.
