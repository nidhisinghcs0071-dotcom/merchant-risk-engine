"""
Add the three missing fraud patterns to the existing dataset.

Additive only — nothing already in the tables is changed.

  Rule 4  card fan-out     : one card used at several merchants in a day
  Rule 5  PAN collision    : one PAN registered under several merchant IDs
  Rule 6  KYC gate         : merchant transacting while KYC is not approved

Writes new CSVs plus an updated answer key.
"""

import random
import string
from datetime import date, timedelta

import pandas as pd

SEED = 99
random.seed(SEED)

END_DATE = date(2024, 6, 30)

N_FANOUT = 10        # cards fanned out across merchants
N_PAN_GROUPS = 8     # groups of merchant IDs sharing one PAN
N_KYC = 12           # merchants transacting without approved KYC

FIRST = ["Ravi", "Sunita", "Amit", "Priya", "Vikram", "Anjali", "Rahul", "Meena",
         "Suresh", "Kavita", "Arjun", "Deepa", "Manoj", "Rekha", "Sanjay", "Pooja"]
LAST = ["Kumar", "Sharma", "Verma", "Singh", "Gupta", "Reddy", "Nair", "Das",
        "Patel", "Joshi", "Mehta", "Iyer", "Bose", "Rao"]
BIZ = ["Kirana Store", "Tea Stall", "Mobile Repair", "Tailors", "Medical Store",
       "Bakery", "Hardware", "Salon", "Stationery", "Sweets", "Electricals"]


def make_card():
    return f"4{random.randint(10,99)}XXXXXXXXX{random.randint(1000,9999)}"


def make_device():
    return "DEV-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=10))


def make_pan():
    return ("".join(random.choices(string.ascii_uppercase, k=5))
            + "".join(random.choices(string.digits, k=4))
            + random.choice(string.ascii_uppercase))


merchants = pd.read_csv("data/merchants.csv")
txns = pd.read_csv("data/transactions.csv")
key = pd.read_csv("_answer_key.csv")

existing = set(merchants.merchant_id)
clean = [m for m in existing
         if m not in set(key.merchant_id)]          # don't reuse planted merchants

new_txns = []
new_merchants = []
new_key = []

next_txn = 950000
next_mid = 600


def add_txn(mid, day, amount, ttype, instrument):
    global next_txn
    new_txns.append({
        "txn_id": f"T{next_txn:05d}",
        "merchant_id": mid,
        "txn_date": day,
        "amount": round(amount, 2),
        "txn_type": ttype,
        "instrument_id": instrument,
        "status": "SUCCESS",
    })
    next_txn += 1


# ---------------------------------------------------------------------------
# Rule 4 — card fan-out
# One card, one day, spread across 3-6 merchants, well over the limit.
# The merchants themselves are innocent; the CARD is the suspicious entity.
# ---------------------------------------------------------------------------
fanout_cards = []
for _ in range(N_FANOUT):
    card = make_card()
    day = END_DATE - timedelta(days=random.randint(1, 40))
    victims = random.sample(clean, random.randint(3, 6))
    for mid in victims:
        for _ in range(random.randint(1, 2)):
            add_txn(mid, day, random.uniform(4000, 9000), "CARD", card)
    fanout_cards.append({"entity": card, "pattern": "fanout", "txn_date": str(day)})


# ---------------------------------------------------------------------------
# Rule 5 — PAN collision
# One person registers 2-3 merchant IDs under the same PAN, different devices.
# Distinct from evasion: none of these is on the fraud list.
# ---------------------------------------------------------------------------
for _ in range(N_PAN_GROUPS):
    pan = make_pan()
    group = []
    for _ in range(random.randint(2, 3)):
        mid = f"M{next_mid:05d}"
        next_mid += 1
        group.append(mid)
        new_merchants.append({
            "merchant_id": mid,
            "merchant_name": f"{random.choice(FIRST)} {random.choice(LAST)}",
            "business_name": f"{random.choice(LAST)} {random.choice(BIZ)}",
            "pan": pan,
            "device_id": make_device(),
            "onboarding_date": END_DATE - timedelta(days=random.randint(30, 120)),
            "kyc_status": "APPROVED",
            "kyb_status": "NOT_DONE",
            "pincode": random.choice(merchants.pincode.astype(str).tolist()),
        })
        for offset in range(random.randint(3, 8)):
            day = END_DATE - timedelta(days=offset)
            for _ in range(random.randint(2, 5)):
                add_txn(mid, day, random.uniform(500, 3000),
                        random.choice(["CARD", "QR"]), make_card())
        new_key.append({"merchant_id": mid, "pattern": "pan_collision"})


# ---------------------------------------------------------------------------
# Rule 6 — KYC gate
# Merchant transacting above the limit while KYC is PENDING or REJECTED.
# ---------------------------------------------------------------------------
for _ in range(N_KYC):
    mid = f"M{next_mid:05d}"
    next_mid += 1
    new_merchants.append({
        "merchant_id": mid,
        "merchant_name": f"{random.choice(FIRST)} {random.choice(LAST)}",
        "business_name": f"{random.choice(LAST)} {random.choice(BIZ)}",
        "pan": make_pan(),
        "device_id": make_device(),
        "onboarding_date": END_DATE - timedelta(days=random.randint(10, 60)),
        "kyc_status": random.choice(["PENDING", "REJECTED"]),
        "kyb_status": "NOT_DONE",
        "pincode": random.choice(merchants.pincode.astype(str).tolist()),
    })
    # push one day clearly over the 15k limit
    day = END_DATE - timedelta(days=random.randint(0, 20))
    for _ in range(random.randint(4, 8)):
        add_txn(mid, day, random.uniform(3000, 6000),
                random.choice(["CARD", "QR"]), make_card())
    # plus ordinary days either side
    for offset in range(1, random.randint(5, 15)):
        d2 = day - timedelta(days=offset)
        for _ in range(random.randint(1, 4)):
            add_txn(mid, d2, random.uniform(300, 2000),
                    random.choice(["CARD", "QR"]), make_card())
    new_key.append({"merchant_id": mid, "pattern": "kyc_breach"})


# ---------------------------------------------------------------------------
# write out
# ---------------------------------------------------------------------------
merchants_out = pd.concat([merchants, pd.DataFrame(new_merchants)], ignore_index=True)
txns_out = pd.concat([txns, pd.DataFrame(new_txns)], ignore_index=True)
txns_out = txns_out.sort_values(["txn_date", "merchant_id"]).reset_index(drop=True)

key_out = pd.concat([key, pd.DataFrame(new_key)], ignore_index=True)

merchants_out.to_csv("data/merchants_v2.csv", index=False)
txns_out.to_csv("data/transactions_v2.csv", index=False)
key_out.to_csv("_answer_key_v2.csv", index=False)
pd.DataFrame(fanout_cards).to_csv("_answer_key_cards.csv", index=False)

print(f"merchants    {len(merchants):>7,} -> {len(merchants_out):>7,}")
print(f"transactions {len(txns):>7,} -> {len(txns_out):>7,}")
print()
print("planted:")
print(f"  fan-out cards   {N_FANOUT}")
print(f"  PAN collision   {len(pd.DataFrame(new_key).query('pattern==\"pan_collision\"'))} merchants "
      f"in {N_PAN_GROUPS} groups")
print(f"  KYC breach      {N_KYC} merchants")
print()
print("answer keys: _answer_key_v2.csv (merchants), _answer_key_cards.csv (cards)")
