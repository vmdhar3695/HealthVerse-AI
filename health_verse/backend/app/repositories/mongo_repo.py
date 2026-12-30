"""Repository helpers for MongoDB access."""

from __future__ import annotations

from fastapi import HTTPException
from backend.app.core.database import db


def clean(cursor) -> list[dict]:
    return list(cursor)


def get_patient_or_404(pid: str) -> dict:
    p = db.patients.find_one({"Id": pid}, {"_id": 0})
    if not p:
        raise HTTPException(status_code=404, detail="Synthetic patient not found")
    return p
