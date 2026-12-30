"""Import cleaned Synthea EHR CSV tables into MongoDB (excluding direct PII fields)."""

from __future__ import annotations

import csv
import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
SYNTHEA_DIR = ROOT / "HealthTwin" / "Cleaned_Data"
PII_FIELDS = {"SSN", "DRIVERS", "PASSPORT", "ADDRESS", "FIRST", "LAST", "MAIDEN", "LAT", "LON"}


def load_collection(db, name: str, rows, batch_size: int = 5000) -> int:
    col = db[name]
    col.delete_many({})
    batch, total = [], 0
    for row in rows:
        batch.append(row)
        if len(batch) >= batch_size:
            col.insert_many(batch, ordered=False)
            total += len(batch)
            batch = []
    if batch:
        col.insert_many(batch, ordered=False)
        total += len(batch)
    print(f"{name}: {total}")
    return total


def import_synthea(db=None) -> None:
    if db is None:
        client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=10000)
        db = client[os.getenv("MONGO_DB", "health_verse")]

    if db.name != "health_verse_demo":
        raise RuntimeError("Synthea import replaces clinical collections and requires the health_verse_demo database")

    for f in sorted(SYNTHEA_DIR.glob("*.csv")):
        with f.open(encoding="utf-8-sig") as h:
            rows = csv.DictReader(h)
            load_collection(db, f.stem, ({k: v for k, v in r.items() if k not in PII_FIELDS} for r in rows))
            db[f.stem].create_index("Id" if f.stem == "patients" else "PATIENT")


if __name__ == "__main__":
    import_synthea()
