"""Seed demo user accounts, initial hospital queue tokens, and run full dataset import if needed."""

from __future__ import annotations

import argparse
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

from backend.app.core.security import hash_password
from scripts.import_facilities import import_facilities
from scripts.import_schemes import import_schemes_and_hospital
from scripts.import_synthea import import_synthea

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def seed_demo(full_import: bool = False) -> None:
    client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=10000)
    db = client[os.getenv("MONGO_DB", "health_verse")]

    if db.name != "health_verse_demo":
        raise RuntimeError("Demo seeding requires the health_verse_demo database")

    if full_import:
        import_synthea(db)
        import_facilities(db)
        import_schemes_and_hospital(db)

    first_patient = db.patients.find_one({}, {"Id": 1})
    sample_pid = first_patient["Id"] if first_patient else None
    demo_users = [
        ("patient@healthverse.demo", "DemoPass123!", "patient", sample_pid, "Demo Patient"),
        ("doctor@healthverse.demo", "DemoPass123!", "doctor", None, "Demo Clinician"),
        ("admin@healthverse.demo", "DemoPass123!", "admin", None, "Hospital Operations Admin"),
        ("superadmin@healthverse.demo", "DemoPass123!", "super_admin", None, "Platform Super Admin"),
    ]
    for email, pw, role, pid, name in demo_users:
        if not db.users.find_one({"email": email}):
            db.users.insert_one(
                {
                    "id": str(uuid.uuid4()),
                    "email": email,
                    "password_hash": hash_password(pw),
                    "role": role,
                    "patient_id": pid,
                    "full_name": name,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            )
    print("Demo accounts verified in MongoDB.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--full-import", action="store_true", help="Re-import all CSV and GeoJSON collections.")
    args = parser.parse_args()
    seed_demo(full_import=args.full_import)
