"""
generate_sample_data.py

Creates a synthetic "messy" sales dataset with realistic data-quality
problems, so the checker has something meaningful to catch.

Run this once to create data/raw_sales_data.csv
"""

import pandas as pd
import numpy as np
import random
import os

random.seed(42)
np.random.seed(42)

os.makedirs("data", exist_ok=True)

regions = ["North", "South", "East", "West"]
products = ["Widget A", "Widget B", "Widget C", "Widget D", "Widget E"]

n_rows = 500
rows = []

for i in range(n_rows):
    order_id = f"ORD{1000 + i}"
    product = random.choice(products)
    region = random.choice(regions)
    quantity = random.randint(1, 50)
    unit_price = round(random.uniform(10, 500), 2)
    order_date = pd.Timestamp("2025-01-01") + pd.Timedelta(days=random.randint(0, 300))

    rows.append({
        "order_id": order_id,
        "product": product,
        "region": region,
        "quantity": quantity,
        "unit_price": unit_price,
        "order_date": order_date.strftime("%Y-%m-%d"),
    })

df = pd.DataFrame(rows)

# --- Inject realistic data quality problems ---

# 1. Missing values (scattered across columns)
for col in ["product", "region", "unit_price", "quantity"]:
    missing_idx = df.sample(frac=0.03, random_state=random.randint(1, 999)).index
    df.loc[missing_idx, col] = np.nan

# 2. Duplicate rows (exact copies)
dup_rows = df.sample(n=15, random_state=1)
df = pd.concat([df, dup_rows], ignore_index=True)

# 3. Out-of-range values
neg_idx = df.sample(n=10, random_state=2).index
df.loc[neg_idx, "quantity"] = -abs(df.loc[neg_idx, "quantity"])

zero_price_idx = df.sample(n=8, random_state=3).index
df.loc[zero_price_idx, "unit_price"] = 0

extreme_idx = df.sample(n=5, random_state=4).index
df.loc[extreme_idx, "unit_price"] = 999999

# 4. Wrong data types (numbers stored as text with junk characters)
df["unit_price"] = df["unit_price"].astype(object)
df["quantity"] = df["quantity"].astype(object)

text_price_idx = df.sample(n=12, random_state=5).index
df.loc[text_price_idx, "unit_price"] = df.loc[text_price_idx, "unit_price"].astype(str) + "$"

bad_qty_idx = df.sample(n=6, random_state=6).index
df.loc[bad_qty_idx, "quantity"] = "N/A"

# 5. Inconsistent date formats
bad_date_idx = df.sample(n=10, random_state=7).index
df.loc[bad_date_idx, "order_date"] = "31/02/2025"  # invalid date

# 6. Inconsistent text casing / stray whitespace (common real-world mess)
case_idx = df.sample(n=15, random_state=8).index
df.loc[case_idx, "region"] = df.loc[case_idx, "region"].str.lower() + "  "

# Shuffle rows so problems aren't clustered
df = df.sample(frac=1, random_state=9).reset_index(drop=True)

df.to_csv("data/raw_sales_data.csv", index=False)
print(f"Generated data/raw_sales_data.csv with {len(df)} rows.")
