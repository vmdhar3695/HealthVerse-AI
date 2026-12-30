"""Privacy-by-design security: Argon2 hashing, JWT tokens, RBAC, consent checks, and audit logs."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Header

from backend.app.core.config import JWT_SECRET, REQUIRE_AUTH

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
        "exp": int((now + timedelta(hours=8)).timestamp()),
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
    return decode_access_token(authorization.split(" ", 1)[1].strip())


def require_user(user: Optional[dict] = Depends(get_optional_user)) -> dict:
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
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


def assert_patient_access(db, actor: Optional[dict], patient_id: str, action: str = "read") -> None:
    if actor is None:
        if REQUIRE_AUTH:
            log_audit(db, None, action, "patient", patient_id, status="denied", details="Missing token")
            raise HTTPException(status_code=401, detail="Authentication required")
        log_audit(db, None, action, "patient", patient_id, status="allowed", details="Synthetic demo access")
        return

    role = actor.get("role")
    if role == "patient":
        if actor.get("patient_id") and actor["patient_id"] != patient_id:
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
                "$or": [{"grantee_email": actor.get("email")}, {"grantee_email": "*"}],
            }
        )
        if not consent:
            log_audit(db, actor, action, "patient", patient_id, status="denied", details="No active patient consent")
            raise HTTPException(status_code=403, detail="Explicit patient consent is required for doctor access")
        log_audit(db, actor, action, "patient", patient_id, status="allowed", details=f"consent_id={consent.get('id')}")
        return

    if role == "admin":
        log_audit(db, actor, action, "patient", patient_id, status="denied", details="Admin blocked from medical records")
        raise HTTPException(status_code=403, detail="Hospital administrators cannot access private medical records")

    raise HTTPException(status_code=403, detail="Unsupported role")
