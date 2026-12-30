"""Central configuration loaded from root .env."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[3]
load_dotenv(ROOT_DIR / ".env")

MONGO_URI = os.getenv("MONGO_URI") or "mongodb://localhost:27017"
MONGO_DB = os.getenv("MONGO_DB", "health_verse")
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]
JWT_SECRET = os.getenv("JWT_SECRET", "")
DEMO_MODE = os.getenv("DEMO_MODE", "").lower() == "true" and MONGO_DB == "health_verse_demo"
REQUIRE_AUTH = not DEMO_MODE
ARTIFACTS_DIR = ROOT_DIR / "ml" / "artifacts"
