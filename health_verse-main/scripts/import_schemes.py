"""Import government health schemes and cleaned hospital operations CSVs into MongoDB."""

from __future__ import annotations

import csv
import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient

from scripts.import_synthea import load_collection

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
SCHEMES_PATH = ROOT / "RuralHealthLocator" / "Data_Raw" / "government_schemes" / "india_government_health_schemes.csv"
HOSP_DIR = ROOT / "AIHospitalQueueOptimizer" / "Data_Cleaned"


def import_schemes_and_hospital(db=None) -> None:
    if db is None:
        client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=10000)
        db = client[os.getenv("MONGO_DB", "health_verse")]

    with SCHEMES_PATH.open(encoding="utf-8-sig") as h:
        load_collection(db, "schemes", csv.DictReader(h))

    for f in sorted(HOSP_DIR.glob("*.csv")):
        with f.open(encoding="utf-8-sig") as h:
            load_collection(db, f"hospital_{f.stem}", csv.DictReader(h))


if __name__ == "__main__":
    import_schemes_and_hospital()
