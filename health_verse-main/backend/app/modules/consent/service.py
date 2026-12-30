"""Consent management and audit log queries."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException

from backend.app.core.config import DEMO_MODE
from backend.app.core.database import db
from backend.app.core.security import log_audit
from backend.app.repositories.mongo_repo import clean, get_patient_or_404
from backend.app.schemas.common import ConsentInput


def grant_consent(body: ConsentInput, user: dict | None) -> dict:
    get_patient_or_404(body.patient_id)
    if user and user.get("role") not in {"patient"}:
        raise HTTPException(status_code=403, detail="Only patients can grant consent")
    email = body.grantee_email.strip().lower()
    doctor = None if DEMO_MODE else db.users.find_one({"email": email, "role": "doctor", "disabled": {"$ne": True}})
    if not DEMO_MODE and (
        not user or user.get("patient_id") != body.patient_id
        or not doctor or not doctor.get("hospital_id") or not db.appointment_slots.find_one({
            "patient_id": body.patient_id,
            "$or": [{"doctor_id": doctor["id"]}, {"doctor_uid": doctor["id"]}],
            "hospital_id": doctor["hospital_id"],
            "status": {"$in": ["booked", "confirmed", "checked_in", "in_consultation", "completed"]},
        })
        or body.scope not in {"passport_and_twin_read", "passport_read_and_verify"}
    ):
        raise HTTPException(403, "Select an eligible doctor and permission")
    cid = str(uuid.uuid4() if DEMO_MODE else uuid.uuid5(
        uuid.NAMESPACE_URL, f"healthverse:consent:{body.patient_id}:{doctor['id']}:{body.scope}"
    ))
    doc = {
        "id": cid,
        "patient_id": body.patient_id,
        "grantee_email": body.grantee_email.strip().lower(),
        "grantee_role": body.grantee_role,
        "grantee_id": doctor["id"] if doctor else None,
        "scope": body.scope,
        "active": True,
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db.consents.update_one({"_id": cid}, {"$set": doc, "$unset": {"revoked_at": ""}}, upsert=True)
    log_audit(db, user, "grant_consent", "consent", cid, details=f"patient={body.patient_id}")
    doc.pop("_id", None)
    return doc


def list_consents(pid: str) -> list[dict]:
    return clean(db.consents.find({"patient_id": pid}, {"_id": 0}).sort("created_at", -1))


def revoke_consent(consent_id: str, user: dict | None) -> dict:
    res = db.consents.update_one(
        {"id": consent_id, **({} if DEMO_MODE and not user else {"patient_id": (user or {}).get("patient_id")})},
        {"$set": {"active": False, "revoked_at": datetime.now(timezone.utc).isoformat()}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Consent not found")
    log_audit(db, user, "revoke_consent", "consent", consent_id)
    return {"id": consent_id, "active": False}


def list_audit_logs(limit: int = 40) -> list[dict]:
    return clean(db.audit_logs.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit))
