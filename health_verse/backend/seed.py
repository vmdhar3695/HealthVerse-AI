"""Seed cleaned HealthVerse AI synthetic/public datasets into MongoDB."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import GEOSPHERE, MongoClient

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

SOURCE_DATA = ROOT / "source_data"
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "health_verse")
PII_FIELDS = {"SSN", "DRIVERS", "PASSPORT", "ADDRESS", "FIRST", "LAST", "MAIDEN", "LAT", "LON"}


def load_collection(db, name: str, rows, batch_size: int = 5000) -> int:
    col = db[name]
    col.delete_many({})
    batch = []
    total = 0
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


def main() -> None:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=10000)
    client.admin.command("ping")
    db = client[MONGO_DB]

    for f in sorted((SOURCE_DATA / "HealthTwin" / "Cleaned_Data").glob("*.csv")):
        with f.open(encoding="utf-8-sig") as h:
            rows = csv.DictReader(h)
            load_collection(
                db,
                f.stem,
                ({k: v for k, v in r.items() if k not in PII_FIELDS} for r in rows),
            )
            db[f.stem].create_index("Id" if f.stem == "patients" else "PATIENT")

    for f in sorted((SOURCE_DATA / "AIHospitalQueueOptimizer" / "Data_Cleaned").glob("*.csv")):
        with f.open(encoding="utf-8-sig") as h:
            load_collection(db, f"hospital_{f.stem}", csv.DictReader(h))

    geo_path = SOURCE_DATA / "RuralHealthLocator" / "Data_Cleaned" / "india_healthcare_facilities_cleaned.geojson"
    features = json.loads(geo_path.read_text(encoding="utf-8"))["features"]
    load_collection(
        db,
        "facilities",
        (
            {
                "source_id": r.get("id"),
                "location": r["geometry"],
                "properties": r["properties"],
            }
            for r in features
            if r.get("geometry") and r["geometry"].get("type") == "Point"
        ),
    )
    db.facilities.create_index([("location", GEOSPHERE)])
    db.facilities.create_index("properties.cleaned_category")

    schemes_path = SOURCE_DATA / "RuralHealthLocator" / "Data_Raw" / "government_schemes" / "india_government_health_schemes.csv"
    with schemes_path.open(encoding="utf-8-sig") as h:
        load_collection(db, "schemes", csv.DictReader(h))

    print("Seeding completed successfully.")


if __name__ == "__main__":
    main()
