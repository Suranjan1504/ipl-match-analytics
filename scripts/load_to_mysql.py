"""Load cleaned IPL CSV files into the pre-created MySQL tables."""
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

m = pd.read_csv(ROOT / "data" / "processed" / "matches_clean.csv", parse_dates=["date"])
m = m.rename(columns={"id": "match_id", "date": "match_date"})
d = pd.read_csv(ROOT / "data" / "processed" / "deliveries_clean.csv", low_memory=False)
d = d.rename(columns={"over": "over_no"})

with engine.begin() as conn:
    match_count = conn.execute(text("SELECT COUNT(*) FROM matches")).scalar()
    delivery_count = conn.execute(text("SELECT COUNT(*) FROM deliveries")).scalar()

if match_count > 0 or delivery_count > 0:
    raise RuntimeError("At least one table already contains data. Stopping to prevent duplicate inserts.")

print(f"Loading {len(m):,} matches...", flush=True)
m.to_sql("matches", engine, if_exists="append", index=False, chunksize=500)
print(f"Loading {len(d):,} deliveries...", flush=True)
d.to_sql("deliveries", engine, if_exists="append", index=False, chunksize=500)

with engine.connect() as conn:
    nm = conn.execute(text("SELECT COUNT(*) FROM matches")).scalar()
    nd = conn.execute(text("SELECT COUNT(*) FROM deliveries")).scalar()

assert nm == len(m), "Matches row count mismatch!"
assert nd == len(d), "Deliveries row count mismatch!"
print(f"Loaded and verified {nm:,} matches and {nd:,} deliveries.")
