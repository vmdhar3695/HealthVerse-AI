"""MongoDB database client and handle."""

from __future__ import annotations

from pymongo import MongoClient
from backend.app.core.config import MONGO_DB, MONGO_URI

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000, connect=False)
db = client[MONGO_DB]
