"""Consent management and audit log queries."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from fastapi import HTTPException

from backend.app.core.database import db
from backend.app.core.security import log_audit
from backend.app.repositories.mongo_repo import clean, get_patient_or_404
from backend.app.schemas.common import ConsentInput


def grant_consent(body: ConsentInput, user: dict | None) -> dict:
    get_patient_or_404(body.patient_id)
    if user and user.get("role") not in {"patient"}:
        raise HTTPException(status_code=403, detail="Only patients can grant consent")
    cid = str(uuid.uuid4())
    doc = {
        "id": cid,
        "patient_id": body.patient_id,
        "grantee_email": body.grantee_email.strip().lower(),
        "grantee_role": body.grantee_role,
        "scope": body.scope,
        "active": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db.consents.insert_one(doc)
    log_audit(db, user, "grant_consent", "consent", cid, details=f"patient={body.patient_id}")
    doc.pop("_id", None)
    return doc


def list_consents(pid: str) -> list[dict]:
    return clean(db.consents.find({"patient_id": pid}, {"_id": 0}).sort("created_at", -1))


def revoke_consent(consent_id: str, user: dict | None) -> dict:
    res = db.consents.update_one(
        {"id": consent_id},
        {"$set": {"active": False, "revoked_at": datetime.now(timezone.utc).isoformat()}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Consent not found")
    log_audit(db, user, "revoke_consent", "consent", consent_id)
    return {"id": consent_id, "active": False}


def list_audit_logs(limit: int = 40) -> list[dict]:
    return clean(db.audit_logs.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit))
