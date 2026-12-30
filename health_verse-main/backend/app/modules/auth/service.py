"""Authentication service using Argon2 and JWT."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from fastapi import HTTPException

from backend.app.core.database import db
from backend.app.core.security import create_access_token, hash_password, log_audit, verify_password
from backend.app.schemas.common import LoginInput, RegisterInput


def register_user(body: RegisterInput) -> dict:
    email = body.email.strip().lower()
    if db.users.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="Email already registered")
    uid = str(uuid.uuid4())
    db.users.insert_one(
        {
            "id": uid,
            "email": email,
            "password_hash": hash_password(body.password),
            "role": body.role,
            "patient_id": body.patient_id,
            "full_name": body.full_name,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    token = create_access_token(uid, email, body.role, body.patient_id)
    log_audit(db, {"sub": uid, "role": body.role}, "register", "user", uid)
    return {"access_token": token, "token_type": "bearer", "role": body.role, "patient_id": body.patient_id}


def login_user(body: LoginInput) -> dict:
    email = body.email.strip().lower()
    u = db.users.find_one({"email": email})
    if not u or not verify_password(body.password, u["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token(u["id"], email, u["role"], u.get("patient_id"))
    log_audit(db, {"sub": u["id"], "role": u["role"]}, "login", "user", u["id"])
    return {"access_token": token, "token_type": "bearer", "role": u["role"], "patient_id": u.get("patient_id")}


def demo_login_role(role: str, patient_id: str | None = None) -> dict:
    if role == "patient" and not patient_id:
        first_p = db.patients.find_one({}, {"Id": 1})
        patient_id = first_p["Id"] if first_p else None
    uid = f"demo-{role}"
    email = f"{role}@healthverse.demo"
    token = create_access_token(uid, email, role, patient_id if role == "patient" else None)
    log_audit(db, {"sub": uid, "role": role}, "demo_login", "session", uid)
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": role,
        "email": email,
        "patient_id": patient_id if role == "patient" else None,
    }
