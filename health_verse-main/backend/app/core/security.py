"""Privacy-by-design security: Argon2 hashing, JWT tokens, RBAC (incl. super_admin), consent checks, and audit logs."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Header

from backend.app.core.config import DEMO_MODE, JWT_SECRET, REQUIRE_AUTH

_ph = PasswordHasher()
_EPHEMERAL_SECRET = secrets.token_urlsafe(32)


def _secret() -> str:
    return JWT_SECRET or _EPHEMERAL_SECRET


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, password)
    except VerifyMismatchError:
        return False


def create_access_token(user_id: str, email: str, role: str, patient_id: Optional[str] = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "patient_id": patient_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=15)).timestamp()),
    }
    return jwt.encode(payload, _secret(), algorithm="HS256")


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, _secret(), algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token") from exc


def get_optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[dict]:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    return authenticate_token(authorization.split(" ", 1)[1].strip())


def authenticate_token(token: str) -> dict:
    if DEMO_MODE:
        return decode_access_token(token)
    from backend.app.core.firebase_identity import verified_identity, workspace_user
    return workspace_user(verified_identity(token))


def require_user(user: Optional[dict] = Depends(get_optional_user)) -> dict:
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def require_super_admin(user: Optional[dict] = Depends(get_optional_user)) -> Optional[dict]:
    if user is None:
        if REQUIRE_AUTH:
            raise HTTPException(status_code=401, detail="Super Admin authentication required")
        return None
    if user.get("role") != "super_admin":
        raise HTTPException(status_code=403, detail="Super Admin privileges required")
    return user


def log_audit(
    db,
    actor: Optional[dict],
    action: str,
    resource_type: str,
    resource_id: str,
    status: str = "allowed",
    details: str = "",
) -> None:
    db.audit_logs.insert_one(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor_id": actor.get("sub") if actor else "anonymous_demo",
            "actor_role": actor.get("role") if actor else "demo",
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "status": status,
            "details": details,
        }
    )


def doctor_consent_filter(actor: dict) -> dict:
    if DEMO_MODE:
        return {"grantee_email": {"$in": [actor.get("email"), "*"]}}
    return {
        "grantee_id": actor["sub"],
        "expires_at": {"$gt": datetime.now(timezone.utc).isoformat()},
    }


def assert_patient_access(db, actor: Optional[dict], patient_id: str, action: str = "read") -> None:
    if actor is None:
        if REQUIRE_AUTH:
            raise HTTPException(status_code=401, detail="Authentication required")
        log_audit(db, None, action, "patient", patient_id, status="allowed", details="Synthetic demo access")
        return

    role = actor.get("role")
    if role == "patient":
        if actor.get("patient_id") != patient_id:
            log_audit(db, actor, action, "patient", patient_id, status="denied", details="Cross-patient access blocked")
            raise HTTPException(status_code=403, detail="Patients may only access their own records")
        log_audit(db, actor, action, "patient", patient_id, status="allowed")
        return

    if role == "doctor":
        consent = db.consents.find_one(
            {
                "patient_id": patient_id,
                "grantee_role": "doctor",
                "active": True,
                **doctor_consent_filter(actor),
            }
        )
        permissions = {
            "passport_and_twin_read": {
                "read_twin", "read_twin_history", "read_twin_forecast", "simulate_twin",
                "read_passport", "export_fhir", "list_documents", "summarize_document", "query_rag", "view_original",
            },
            "passport_read_and_verify": {
                "read_passport", "list_documents", "summarize_document", "verify_labs", "view_original",
            },
        }
        if not DEMO_MODE:
            relationship = actor.get("hospital_id") and db.hospitals.find_one({"_id": actor["hospital_id"], "active": True}) and db.appointment_slots.find_one({
                "patient_id": patient_id,
                "$or": [{"doctor_id": actor["sub"]}, {"doctor_uid": actor["sub"]}],
                "hospital_id": actor["hospital_id"],
                "status": {"$in": ["booked", "confirmed", "checked_in", "in_consultation", "completed"]},
            })
            applicable = db.consents.distinct("scope", {
                "patient_id": patient_id, "active": True, "grantee_role": "doctor",
                **doctor_consent_filter(actor),
            })
            if not relationship or not any(action in permissions.get(scope, set()) for scope in applicable):
                consent = None
        if not consent:
            log_audit(db, actor, action, "patient", patient_id, status="denied", details="No active patient consent")
            raise HTTPException(status_code=403, detail="Explicit patient consent is required for doctor access")
        log_audit(db, actor, action, "patient", patient_id, status="allowed", details=f"consent_id={consent.get('id')}")
        return

    if role in {"admin", "super_admin"}:
        log_audit(db, actor, action, "patient", patient_id, status="denied", details=f"{role} blocked from private records")
        raise HTTPException(status_code=403, detail="Operational/system administrators cannot read private patient records without patient consent")

    raise HTTPException(status_code=403, detail="Unsupported role")
