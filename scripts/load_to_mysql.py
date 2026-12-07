"""Load the cleaned IPL CSV files into the pre-created MySQL tables.

Before running:
1. Create the `ipl` database.
2. Run `sql/01_schema_mysql.sql` against that database (it drops/recreates the
   `matches` and `deliveries` tables, so use a fresh database or back up first).
3. Configure IPL_DB_URL in a local .env file.

Run from the project root: python scripts/load_to_mysql.py
"""
import os
from pathlib import Path
from dotenv import load_dotenv
import pandas as pd
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DB_URL = os.getenv("IPL_DB_URL")
if not DB_URL:
    raise RuntimeError("IPL_DB_URL is not set. Copy .env.example to .env and configure your MySQL connection.")
SCHEMA_FILE = ROOT / "sql" / "01_schema_mysql.sql"
if not SCHEMA_FILE.exists():
    raise FileNotFoundError(f"MySQL schema not found: {SCHEMA_FILE}")
engine = create_engine(DB_URL)

# The schema is intentionally run manually before loading because it contains
# DROP TABLE statements. See README.md for the safe first-time setup steps.

# 2. Read cleaned data and align column names with the schema
m = pd.read_csv(ROOT / "data" / "processed" / "matches_clean.csv", parse_dates=["date"])
m = m.rename(columns={"id": "match_id", "date": "match_date"})

d = pd.read_csv(ROOT / "data" / "processed" / "deliveries_clean.csv", low_memory=False)
d = d.rename(columns={"over": "over_no"})

# 3. Load (matches first - deliveries has a foreign key to it)

# 3. Load data into MySQL in batches
with engine.begin() as conn:
    match_count = conn.execute(
        text("SELECT COUNT(*) FROM matches")
    ).scalar()

    delivery_count = conn.execute(
        text("SELECT COUNT(*) FROM deliveries")
    ).scalar()

if match_count > 0 or delivery_count > 0:
    raise RuntimeError(
        "At least one table already contains data. "
        "Stopping to prevent duplicate inserts."
    )

print(f"Loading {len(m):,} matches...", flush=True)

m.to_sql(
    "matches",
    engine,
    if_exists="append",
    index=False,
    chunksize=500
)

print(f"Loading {len(d):,} deliveries...", flush=True)

d.to_sql(
    "deliveries",
    engine,
    if_exists="append",
    index=False,
    chunksize=500
)

with engine.connect() as conn:
    nm = conn.execute(
        text("SELECT COUNT(*) FROM matches")
    ).scalar()
    nd = conn.execute(
        text("SELECT COUNT(*) FROM deliveries")
    ).scalar()

print(f"MySQL matches: {nm:,}")
print(f"MySQL deliveries: {nd:,}")

assert nm == len(m), "Matches row count mismatch!"
assert nd == len(d), "Deliveries row count mismatch!"

print("Dataset loaded and verified successfully!")


# 4. Verify row counts match the CSVs
with engine.connect() as conn:
    nm = conn.execute(text("SELECT COUNT(*) FROM matches")).scalar()
    nd = conn.execute(text("SELECT COUNT(*) FROM deliveries")).scalar()
assert nm == len(m) and nd == len(d), "Row count mismatch!"
print(f"Loaded {nm} matches and {nd} deliveries into MySQL")
