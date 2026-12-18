"""
Synthetic data generator for the merchant risk engine.

Creates three tables and plants three fraud patterns:
  1. Velocity      - same card, same merchant, repeated in one day
  2. Baseline      - merchant's daily volume spikes far above their own history
  3. Evasion       - new merchant shares a device or PAN with a flagged merchant

Output: CSVs ready to load into MySQL.
"""

import random
import string
from datetime import date, timedelta

import numpy as np
import pandas as pd

SEED = 42
N_MERCHANTS = 500
N_DAYS = 90
END_DATE = date(2024, 6, 30)
START_DATE = END_DATE - timedelta(days=N_DAYS - 1)

N_VELOCITY_FRAUD = 15
N_BASELINE_FRAUD = 12
N_EVASION_FRAUD = 8
N_KNOWN_FRAUD = 20          # already on the fraud list before the window

random.seed(SEED)
np.random.seed(SEED)

FIRST = ["Ravi", "Sunita", "Amit", "Priya", "Vikram", "Anjali", "Rahul", "Meena",
         "Suresh", "Kavita", "Arjun", "Deepa", "Manoj", "Rekha", "Sanjay", "Pooja"]
LAST = ["Kumar", "Sharma", "Verma", "Singh", "Gupta", "Reddy", "Nair", "Das",
        "Patel", "Joshi", "Mehta", "Iyer", "Bose", "Rao"]
BIZ = ["Kirana Store", "Tea Stall", "Mobile Repair", "Tailors", "Medical Store",
       "Bakery", "Hardware", "Salon", "Stationery", "Sweets", "Electricals",
       "Fruit Corner", "Dhaba", "Book Depot", "Cycle Works"]
PINCODES = ["110001", "122001", "560034", "400058", "600017", "700019",
            "500081", "411004", "302017", "226010"]


def make_id(prefix, n):
    return f"{prefix}{n:05d}"


def make_pan():
    return ("".join(random.choices(string.ascii_uppercase, k=5))
            + "".join(random.choices(string.digits, k=4))
            + random.choice(string.ascii_uppercase))


def make_device():
    return "DEV-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=10))


def make_card():
    return f"4{random.randint(10,99)}XXXXXXXXX{random.randint(1000,9999)}"


def make_upi():
    return f"{random.choice(FIRST).lower()}{random.randint(10,99)}@upi"


# ----------------------------------------------------------------------------
# merchants
# ----------------------------------------------------------------------------

def build_merchants():
    rows = []
    for i in range(1, N_MERCHANTS + 1):
        onboard = START_DATE - timedelta(days=random.randint(0, 400))
        rows.append({
            "merchant_id": make_id("M", i),
            "merchant_name": f"{random.choice(FIRST)} {random.choice(LAST)}",
            "business_name": f"{random.choice(LAST)} {random.choice(BIZ)}",
            "pan": make_pan(),
            "device_id": make_device(),
            "onboarding_date": onboard,
            "kyc_status": random.choices(["APPROVED", "PENDING", "REJECTED"],
                                         weights=[85, 12, 3])[0],
            "kyb_status": random.choices(["DONE", "NOT_DONE"], weights=[30, 70])[0],
            "pincode": random.choice(PINCODES),
        })
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# transactions
# ----------------------------------------------------------------------------

def normal_day(mid, day, txn_id):
    """A normal trading day for a small merchant."""
    out = []
    n = np.random.poisson(6)
    for _ in range(max(n, 0)):
        ttype = random.choices(["QR", "CARD"], weights=[70, 30])[0]
        out.append({
            "txn_id": make_id("T", txn_id),
            "merchant_id": mid,
            "txn_date": day,
            "amount": round(float(np.random.gamma(2.0, 350)) + 50, 2),
            "txn_type": ttype,
            "instrument_id": make_upi() if ttype == "QR" else make_card(),
            "status": "SUCCESS",
        })
        txn_id += 1
    return out, txn_id


def build_transactions(merchants):
    txns, txn_id = [], 1
    ids = merchants["merchant_id"].tolist()
    days = [START_DATE + timedelta(days=d) for d in range(N_DAYS)]

    velocity_ids = random.sample(ids, N_VELOCITY_FRAUD)
    remaining = [m for m in ids if m not in velocity_ids]
    baseline_ids = random.sample(remaining, N_BASELINE_FRAUD)

    for mid in ids:
        for day in days:
            rows, txn_id = normal_day(mid, day, txn_id)
            txns.extend(rows)

    # --- pattern 1: velocity -------------------------------------------------
    # one card used repeatedly at the same merchant on the same day
    for mid in velocity_ids:
        for _ in range(random.randint(1, 3)):
            day = random.choice(days[10:])
            card = make_card()
            for _ in range(random.randint(3, 6)):
                txns.append({
                    "txn_id": make_id("T", txn_id),
                    "merchant_id": mid,
                    "txn_date": day,
                    "amount": round(random.uniform(4000, 9000), 2),
                    "txn_type": "CARD",
                    "instrument_id": card,
                    "status": "SUCCESS",
                })
                txn_id += 1

    # --- pattern 2: baseline break ------------------------------------------
    # quiet for the whole window, then one day far above their own norm
    for mid in baseline_ids:
        day = random.choice(days[70:])
        for _ in range(random.randint(8, 15)):
            txns.append({
                "txn_id": make_id("T", txn_id),
                "merchant_id": mid,
                "txn_date": day,
                "amount": round(random.uniform(3000, 12000), 2),
                "txn_type": random.choice(["CARD", "QR"]),
                "instrument_id": make_card(),
                "status": "SUCCESS",
            })
            txn_id += 1

    df = pd.DataFrame(txns)
    # a few failures, so nobody forgets to filter on status
    fail = df.sample(frac=0.03, random_state=SEED).index
    df.loc[fail, "status"] = "FAILED"
    return df, velocity_ids, baseline_ids


# ----------------------------------------------------------------------------
# fraud list + evasion
# ----------------------------------------------------------------------------

def build_fraud_list(merchants, velocity_ids):
    """Merchants already known to be fraudulent before the window opens."""
    pool = [m for m in merchants["merchant_id"] if m not in velocity_ids]
    flagged = random.sample(pool, N_KNOWN_FRAUD)
    return pd.DataFrame({
        "merchant_id": flagged,
        "flagged_date": [START_DATE - timedelta(days=random.randint(5, 120))
                         for _ in flagged],
    })


def add_evasion(merchants, fraud_df, txns):
    """
    Flagged merchants re-onboard under a new merchant_id, reusing either the
    same handset or the same PAN. New IDs, new phone, same person.
    """
    parents = random.sample(fraud_df["merchant_id"].tolist(), N_EVASION_FRAUD)
    new_rows, new_txns = [], []
    next_n = N_MERCHANTS + 1
    next_t = 900000

    for parent in parents:
        p = merchants.loc[merchants.merchant_id == parent].iloc[0]
        mid = make_id("M", next_n)
        next_n += 1

        share_device = random.random() < 0.5
        new_rows.append({
            "merchant_id": mid,
            "merchant_name": f"{random.choice(FIRST)} {random.choice(LAST)}",
            "business_name": f"{random.choice(LAST)} {random.choice(BIZ)}",
            "pan": p["pan"] if not share_device else make_pan(),
            "device_id": p["device_id"] if share_device else make_device(),
            "onboarding_date": START_DATE + timedelta(days=random.randint(60, 85)),
            "kyc_status": "APPROVED",
            "kyb_status": "NOT_DONE",
            "pincode": p["pincode"],
        })

        for day_offset in range(random.randint(2, 6)):
            day = END_DATE - timedelta(days=day_offset)
            for _ in range(random.randint(2, 5)):
                new_txns.append({
                    "txn_id": make_id("T", next_t),
                    "merchant_id": mid,
                    "txn_date": day,
                    "amount": round(random.uniform(2000, 8000), 2),
                    "txn_type": random.choice(["CARD", "QR"]),
                    "instrument_id": make_card(),
                    "status": "SUCCESS",
                })
                next_t += 1

    merchants = pd.concat([merchants, pd.DataFrame(new_rows)], ignore_index=True)
    txns = pd.concat([txns, pd.DataFrame(new_txns)], ignore_index=True)
    return merchants, txns, [r["merchant_id"] for r in new_rows]


# ----------------------------------------------------------------------------

def main():
    merchants = build_merchants()
    txns, velocity_ids, baseline_ids = build_transactions(merchants)
    fraud_df = build_fraud_list(merchants, velocity_ids)
    merchants, txns, evasion_ids = add_evasion(merchants, fraud_df, txns)

    txns = txns.sort_values(["txn_date", "merchant_id"]).reset_index(drop=True)

    merchants.to_csv("merchants.csv", index=False)
    txns.to_csv("transactions.csv", index=False)
    fraud_df.to_csv("fraud_merchants.csv", index=False)

    answers = pd.DataFrame(
        [{"merchant_id": m, "pattern": "velocity"} for m in velocity_ids]
        + [{"merchant_id": m, "pattern": "baseline"} for m in baseline_ids]
        + [{"merchant_id": m, "pattern": "evasion"} for m in evasion_ids]
    )
    answers.to_csv("_answer_key.csv", index=False)

    print(f"merchants     {len(merchants):>7,}")
    print(f"transactions  {len(txns):>7,}")
    print(f"fraud list    {len(fraud_df):>7,}")
    print(f"date range    {START_DATE} to {END_DATE}")
    print(f"\nplanted: {N_VELOCITY_FRAUD} velocity, "
          f"{N_BASELINE_FRAUD} baseline, {len(evasion_ids)} evasion")
    print("answer key written to _answer_key.csv - do not publish this file")


if __name__ == "__main__":
    main()
