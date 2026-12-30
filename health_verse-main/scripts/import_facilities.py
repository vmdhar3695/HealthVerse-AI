"""Import cleaned India OSM healthcare facilities GeoJSON into MongoDB with 2dsphere index."""

from __future__ import annotations

import json
import os
from pathlib import Path
from dotenv import load_dotenv
from pymongo import GEOSPHERE, MongoClient

from scripts.import_synthea import load_collection

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
GEO_PATH = ROOT / "RuralHealthLocator" / "Data_Cleaned" / "india_healthcare_facilities_cleaned.geojson"


def import_facilities(db=None) -> None:
    if db is None:
        client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=10000)
        db = client[os.getenv("MONGO_DB", "health_verse")]

    features = json.loads(GEO_PATH.read_text(encoding="utf-8"))["features"]
    load_collection(
        db,
        "facilities",
        (
            {"source_id": r.get("id"), "location": r["geometry"], "properties": r["properties"]}
            for r in features
            if r.get("geometry") and r["geometry"].get("type") == "Point"
        ),
    )
    db.facilities.create_index([("location", GEOSPHERE)])
    db.facilities.create_index("properties.cleaned_category")


if __name__ == "__main__":
    import_facilities()
