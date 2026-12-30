"""Comprehensive Hospital Admin & Platform Super Admin operational service."""

from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import joblib
import pandas as pd
from fastapi import HTTPException
from pymongo import ReturnDocument

from backend.app.core import database as database_mod
from backend.app.core.config import ARTIFACTS_DIR
from backend.app.core.security import log_audit
from backend.app.modules.hospital.service import optimize_staffing, simulate_queue
from backend.app.modules.notifications.service import send_email_notification
from backend.app.repositories.mongo_repo import clean


def _db():
    return database_mod.db


def _create_invite_url(
    email: str,
    role: str,
    hospital_id: str,
    base_url: str | None = None,
    *,
    full_name: str = "",
    specialization: str = "",
) -> str:
    normalized = email.strip().lower()
    raw_token = secrets.token_urlsafe(24)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    expires_at = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    payload = {
        "role": role,
        "hospital_id": hospital_id,
        "full_name": full_name,
        "specialization": specialization,
        "token_hash": token_hash,
        "invite_expires_at": expires_at,
        "email_verified": False,
        "invite_claimed": False,
        "invited_at": _now(),
    }
    collection = _db().patient_invitations if role == "patient" else _db().staff_invitations
    collection.update_one({"_id": normalized}, {"$set": payload}, upsert=True)
    origin = (base_url or os.getenv("PUBLIC_ORIGIN") or "http://localhost:5173").strip().rstrip("/")
    if not origin.startswith(("http://", "https://")):
        origin = "http://localhost:5173"
    return f"{origin}/accept-invite?token={raw_token}"


def refresh_invite_url_for_email(
    email: str,
    hospital_id: str | None = None,
    base_url: str | None = None,
    *,
    template_key: str = "staff_invited",
    context: dict[str, Any] | None = None,
) -> str:
    """Issue a fresh signed-token activation URL for retrying or resending workspace/patient invitations."""
    normalized = email.strip().lower()
    existing_inv = _db().staff_invitations.find_one({"_id": normalized})
    patient_inv = _db().patient_invitations.find_one({"_id": normalized})
    doctor = _db().doctors.find_one({"email": normalized, "status": {"$ne": "archived"}})
    staff = _db().staff_directory.find_one({"email": normalized, "status": {"$ne": "archived"}})
    patient_rec = _db().operational_patients.find_one({"email": normalized, "status": {"$ne": "archived"}})
    hid = (
        hospital_id
        or (existing_inv or {}).get("hospital_id")
        or (patient_inv or {}).get("hospital_id")
        or (doctor or {}).get("hospital_id")
        or (staff or {}).get("hospital_id")
        or (patient_rec or {}).get("hospital_id")
        or ""
    )
    if template_key == "doctor_invited":
        role = "doctor"
    elif template_key == "patient_invited":
        role = "patient"
    else:
        role = (staff or {}).get("role") or (existing_inv or {}).get("role") or ("doctor" if doctor else "admin")

    if role not in {"admin", "doctor", "patient"}:
        origin = (base_url or os.getenv("PUBLIC_ORIGIN") or "http://localhost:5173").strip().rstrip("/")
        if not origin.startswith(("http://", "https://")):
            origin = "http://localhost:5173"
        return f"{origin}/login"

    full_name = (
        (doctor or {}).get("full_name")
        or (staff or {}).get("full_name")
        or (patient_rec or {}).get("full_name")
        or (existing_inv or {}).get("full_name")
        or (patient_inv or {}).get("full_name")
        or (context or {}).get("patient_name")
        or normalized
    )
    specialization = (doctor or {}).get("specialization") or (context or {}).get("specialization") or (existing_inv or {}).get("specialization") or ""
    return _create_invite_url(
        normalized,
        role,
        hid,
        base_url,
        full_name=full_name,
        specialization=specialization,
    )


def verify_invite_token(token: str) -> dict[str, Any]:
    token_hash = hashlib.sha256(token.strip().encode("utf-8")).hexdigest()
    is_patient = False
    inv = _db().staff_invitations.find_one({"token_hash": token_hash})
    if not inv:
        inv = _db().patient_invitations.find_one({"token_hash": token_hash})
        is_patient = bool(inv)
    if not inv:
        raise HTTPException(404, "Invitation link is invalid or expired")
    if inv.get("invite_expires_at") and inv["invite_expires_at"] <= _now():
        raise HTTPException(410, "Invitation link has expired; ask Admin to resend")
    stamp = _now()
    if is_patient or inv.get("role") == "patient":
        _db().patient_invitations.update_one(
            {"_id": inv["_id"]},
            {"$set": {"email_verified": True, "email_verified_at": stamp}},
        )
        _db().operational_patients.update_many(
            {"email": inv["_id"], "status": {"$ne": "archived"}},
            {"$set": {"email_verified": True, "email_verified_at": stamp, "updated_at": stamp}},
        )
    else:
        _db().staff_invitations.update_one(
            {"_id": inv["_id"]},
            {"$set": {"email_verified": True, "email_verified_at": stamp}},
        )
        if inv.get("role") == "doctor":
            _db().doctors.update_many(
                {"email": inv["_id"], "status": {"$ne": "archived"}},
                {"$set": {"email_verified": True, "email_verified_at": stamp, "verification_status": "verified", "updated_at": stamp}},
            )
        _db().staff_directory.update_many(
            {"email": inv["_id"], "status": {"$ne": "archived"}},
            {"$set": {"email_verified": True, "email_verified_at": stamp, "updated_at": stamp}},
        )
    hospital = _db().hospitals.find_one({"_id": inv.get("hospital_id")}, {"name": 1, "city": 1})
    return {
        "email": inv["_id"],
        "role": inv.get("role", "patient" if is_patient else "doctor"),
        "hospital_id": inv.get("hospital_id"),
        "hospital_name": (hospital or {}).get("name", "HealthVerse Partner Hospital"),
        "hospital_city": (hospital or {}).get("city", ""),
        "full_name": inv.get("full_name", ""),
        "specialization": inv.get("specialization", ""),
        "email_verified": True,
        "claimed": bool(inv.get("claimed_by")),
    }


def complete_invite_activation(token: str, method: str = "google") -> dict[str, Any]:
    info = verify_invite_token(token)
    target_col = _db().patient_invitations if info["role"] == "patient" else _db().staff_invitations
    target_col.update_one(
        {"_id": info["email"]},
        {"$set": {"activation_method": method, "activated_at": _now()}},
    )
    return {**info, "activated": True, "activation_method": method}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


DEFAULT_ROLE_PERMISSIONS: dict[str, dict[str, Any]] = {
    "super_admin": {
        "label": "Platform Super Admin",
        "scope": "platform",
        "permissions": [
            "hospitals:create", "hospitals:approve", "hospitals:suspend", "admins:assign",
            "audit:global", "settings:platform", "analytics:global", "directory:review",
        ],
    },
    "admin": {
        "label": "Hospital Administrator",
        "scope": "hospital",
        "permissions": [
            "departments:manage", "doctors:manage", "schedules:manage", "staff:manage",
            "patients:register", "appointments:manage", "queues:manage", "resources:manage",
            "analytics:hospital", "settings:hospital", "notifications:send",
        ],
    },
    "hospital_manager": {
        "label": "Hospital Operations Manager",
        "scope": "hospital",
        "permissions": ["departments:manage", "appointments:manage", "queues:manage", "resources:manage", "analytics:hospital"],
    },
    "receptionist": {
        "label": "Front Desk Receptionist",
        "scope": "hospital",
        "permissions": ["patients:register", "appointments:manage", "queues:check_in", "queues:walk_in"],
    },
    "nurse": {
        "label": "Triage & Ward Nurse",
        "scope": "hospital",
        "permissions": ["queues:manage", "queues:priority", "resources:beds"],
    },
    "lab_technician": {
        "label": "Diagnostics & Lab Technician",
        "scope": "hospital",
        "permissions": ["appointments:view", "resources:equipment"],
    },
    "pharmacist": {
        "label": "Hospital Pharmacist",
        "scope": "hospital",
        "permissions": ["appointments:view", "resources:view"],
    },
    "queue_manager": {
        "label": "Queue Coordinator",
        "scope": "hospital",
        "permissions": ["queues:manage", "queues:call_next", "queues:reassign"],
    },
}


def _admin_hospital_ids(user: dict) -> list[str]:
    ids: list[str] = []
    if user.get("hospital_id"):
        ids.append(str(user["hospital_id"]).strip())
    db_user = _db().users.find_one({"_id": user.get("sub")}, {"hospital_id": 1, "managed_hospital_ids": 1})
    if db_user:
        if db_user.get("hospital_id"):
            ids.append(str(db_user["hospital_id"]).strip())
        for mhid in db_user.get("managed_hospital_ids") or []:
            if mhid:
                ids.append(str(mhid).strip())
    # Preserve order without duplicates
    return list(dict.fromkeys(i for i in ids if i))


def resolve_hospital_scope(
    user: dict,
    requested_hospital_id: str | None = None,
    *,
    required_for_super: bool = False,
    allow_unassigned_read: bool = False,
) -> str | None:
    """Enforce strict Super Admin vs Hospital Admin tenant boundaries."""
    role = user.get("role")
    if role == "super_admin":
        hid = (requested_hospital_id or "").strip() or None
        if required_for_super and not hid:
            raise HTTPException(422, "Select a hospital_id for this operation")
        if hid and not _db().hospitals.find_one({"_id": hid, "status": {"$ne": "archived"}}):
            raise HTTPException(404, "Hospital not found")
        return hid

    if role == "admin":
        owned = _admin_hospital_ids(user)
        req = (requested_hospital_id or "").strip()
        if req:
            if req not in owned:
                log_audit(_db(), user, "cross_hospital_access", "hospital", req, status="denied")
                raise HTTPException(403, "Hospital administrators cannot access another hospital's records")
            target = req
        else:
            if not owned:
                if allow_unassigned_read:
                    return "__unassigned__"
                raise HTTPException(422, "Create or select an active hospital first before managing hospital resources")
            target = owned[0]

        hospital = _db().hospitals.find_one({"_id": target, "status": {"$ne": "archived"}})
        if not hospital or not hospital.get("active", False):
            if allow_unassigned_read and not hospital:
                return "__unassigned__"
            raise HTTPException(403, "Assigned hospital is not currently active")
        return target

    raise HTTPException(403, "Administrative role required")


def _build_location(lat: float | None, lon: float | None) -> dict[str, Any] | None:
    if lat is None or lon is None:
        return None
    return {"type": "Point", "coordinates": [float(lon), float(lat)]}


def _sync_hospital_departments(hospital_id: str) -> None:
    names = [
        d["name"]
        for d in _db().departments.find(
            {"hospital_id": hospital_id, "status": "active"},
            {"name": 1},
        ).sort("name", 1)
    ]
    _db().hospitals.update_one({"_id": hospital_id}, {"$set": {"departments": names, "updated_at": _now()}})


def _estimate_wait_minutes(queue_ahead: int, stage: str = "Consultation", patient_type: str = "Walk-in") -> float:
    path = ARTIFACTS_DIR / "hospital.joblib"
    if path.exists():
        try:
            model, cols = joblib.load(path)
            stage_col = f"stage_{stage}" if f"stage_{stage}" in cols else next((c for c in cols if c.startswith("stage_")), None)
            row: dict[str, Any] = {"type": patient_type, "queue": max(0, queue_ahead)}
            if stage_col:
                row[stage_col] = 1
            x = pd.DataFrame([row]).reindex(columns=cols, fill_value=0)
            return round(max(3.0, float(model.predict(x)[0])), 1)
        except Exception:
            pass
    return round(max(5.0, queue_ahead * 8.5 + (6.0 if patient_type == "Emergency" else 9.0)), 1)


def _next_sequence(counter_key: str) -> int:
    doc = _db().counters.find_one_and_update(
        {"_id": counter_key},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return int(doc["seq"])


# ---------------------------------------------------------------------------
# 1. Hospitals Management (Super Admin creates/approves; Admin views/updates own)
# ---------------------------------------------------------------------------

def list_hospitals(user: dict, *, status: str | None = None, city: str | None = None, search: str | None = None) -> list[dict]:
    query: dict[str, Any] = {"status": {"$ne": "archived"}}
    if user.get("role") == "admin":
        query["_id"] = {"$in": _admin_hospital_ids(user)}
    if status and status != "all":
        if status == "active":
            query["active"] = True
        else:
            query["status"] = status
    if city:
        query["city"] = {"$regex": re.escape(city.strip()), "$options": "i"}
    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        query["$or"] = [{"name": rx}, {"city": rx}, {"registration_number": rx}, {"address": rx}]

    rows = clean(_db().hospitals.find(query, {"_id": 0}).sort("name", 1).limit(500))
    for h in rows:
        hid = h["id"]
        h.setdefault("status", "approved" if h.get("active") else "pending")
        h["department_count"] = _db().departments.count_documents({"hospital_id": hid, "status": {"$ne": "archived"}})
        h["doctor_count"] = _db().doctors.count_documents({"hospital_id": hid, "status": {"$ne": "archived"}}) + (
            0 if _db().doctors.count_documents({"hospital_id": hid}) > 0 else _db().users.count_documents({"hospital_id": hid, "role": "doctor", "disabled": {"$ne": True}})
        )
        h["bed_total"] = _db().beds.count_documents({"hospital_id": hid})
        h["bed_available"] = _db().beds.count_documents({"hospital_id": hid, "status": "available"})
    return rows


def get_hospital_detail(user: dict, hospital_id: str) -> dict:
    resolve_hospital_scope(user, hospital_id)
    h = _db().hospitals.find_one({"_id": hospital_id}, {"_id": 0})
    if not h or h.get("status") == "archived":
        raise HTTPException(404, "Hospital not found")
    h.setdefault("status", "approved" if h.get("active") else "pending")
    return {
        "hospital": h,
        "departments": clean(_db().departments.find({"hospital_id": hospital_id, "status": {"$ne": "archived"}}, {"_id": 0})),
        "doctors": clean(_db().doctors.find({"hospital_id": hospital_id, "status": {"$ne": "archived"}}, {"_id": 0})),
        "staff_count": _db().staff_directory.count_documents({"hospital_id": hospital_id, "status": "active"}),
        "stats": get_hospital_stats(user, hospital_id),
    }


def create_hospital(user: dict, data: dict[str, Any], base_url: str | None = None) -> dict:
    if user.get("role") not in {"super_admin", "admin"}:
        raise HTTPException(403, "Administrator workspace access required to create hospitals")
    hid = uuid.uuid4().hex
    lat = data.get("latitude")
    lon = data.get("longitude")
    is_super = user.get("role") == "super_admin"
    approved = bool(data.get("auto_approve", True)) if is_super else True
    status = "approved" if approved else "pending"
    hospital_doc = {
        "_id": hid,
        "id": hid,
        "name": data["name"].strip(),
        "hospital_type": data.get("hospital_type", "private"),
        "registration_number": data.get("registration_number", "").strip(),
        "email": data.get("email", "").strip().lower(),
        "phone": data.get("phone", "").strip(),
        "emergency_phone": data.get("emergency_phone", "").strip(),
        "website": data.get("website", "").strip(),
        "address": data.get("address", "").strip(),
        "city": data["city"].strip(),
        "state": data.get("state", "").strip(),
        "pincode": data.get("pincode", "").strip(),
        "latitude": lat,
        "longitude": lon,
        "location": _build_location(lat, lon),
        "facilities": data.get("facilities") or [],
        "departments": data.get("departments") or [],
        "operating_hours": data.get("operating_hours") or {"weekdays": "08:00-20:00", "emergency": "24x7"},
        "emergency_24x7": bool(data.get("emergency_24x7", True)),
        "ambulance_available": bool(data.get("ambulance_available", False)),
        "icu_available": bool(data.get("icu_available", False)),
        "pharmacy_available": bool(data.get("pharmacy_available", True)),
        "lab_available": bool(data.get("lab_available", True)),
        "documents": data.get("documents") or [],
        "admin_email": data.get("admin_email", "").strip().lower(),
        "status": status,
        "active": approved,
        "created_by": user["sub"],
        "created_at": _now(),
        "updated_at": _now(),
    }
    _db().hospitals.insert_one(hospital_doc)

    # If a Hospital Admin created this hospital, bind it to their workspace automatically
    if user.get("role") == "admin":
        existing_u = _db().users.find_one({"_id": user["sub"]}, {"hospital_id": 1})
        set_fields = {"updated_at": _now()}
        if not existing_u or not existing_u.get("hospital_id"):
            set_fields["hospital_id"] = hid
        _db().users.update_one(
            {"_id": user["sub"]},
            {"$set": set_fields, "$addToSet": {"managed_hospital_ids": hid}},
        )

    # Create normalized department docs if initial departments were supplied
    for idx, dept_name in enumerate(hospital_doc["departments"]):
        clean_name = dept_name.strip()
        if not clean_name:
            continue
        did = uuid.uuid4().hex
        code = f"{re.sub(r'[^A-Z0-9]', '', clean_name.upper())[:4] or 'DEP'}{idx + 1}"
        _db().departments.insert_one({
            "_id": did,
            "id": did,
            "hospital_id": hid,
            "name": clean_name,
            "code": code,
            "description": f"{clean_name} clinical department",
            "floor": f"Floor {idx + 1}",
            "room_numbers": [f"{(idx + 1) * 100 + 1}"],
            "consultation_fee": 500,
            "status": "active",
            "created_at": _now(),
        })

    # Optional hospital admin invitation provisioning
    admin_email = hospital_doc["admin_email"]
    if admin_email and "@" in admin_email:
        if not _db().users.find_one({"email": admin_email}):
            invite_url = _create_invite_url(admin_email, "admin", hid, base_url, full_name=admin_email)
            send_email_notification(
                admin_email,
                "staff_invited",
                {"role": "Hospital Admin", "hospital_name": hospital_doc["name"], "invite_url": invite_url},
                hospital_id=hid,
                actor_uid=user["sub"],
            )

    log_audit(_db(), user, "create_hospital", "hospital", hid, details=f"name={hospital_doc['name']} status={status}")
    hospital_doc.pop("_id", None)
    return hospital_doc


def update_hospital(user: dict, hospital_id: str, data: dict[str, Any]) -> dict:
    resolve_hospital_scope(user, hospital_id)
    allowed_fields = {
        "name", "hospital_type", "registration_number", "email", "phone", "emergency_phone",
        "website", "address", "city", "state", "pincode", "latitude", "longitude",
        "facilities", "operating_hours", "emergency_24x7", "ambulance_available",
        "icu_available", "pharmacy_available", "lab_available", "documents",
    }
    updates = {k: v for k, v in data.items() if k in allowed_fields and v is not None}
    if "latitude" in updates and "longitude" in updates:
        updates["location"] = _build_location(updates["latitude"], updates["longitude"])
    updates["updated_at"] = _now()
    updated = _db().hospitals.find_one_and_update(
        {"_id": hospital_id, "status": {"$ne": "archived"}},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(404, "Hospital not found")
    log_audit(_db(), user, "update_hospital", "hospital", hospital_id)
    updated.pop("_id", None)
    return updated


def transition_hospital_status(user: dict, hospital_id: str, new_status: str, reason: str = "") -> dict:
    if user.get("role") != "super_admin":
        raise HTTPException(403, "Only Platform Super Admin can change hospital approval status")
    if new_status not in {"approved", "rejected", "suspended", "pending"}:
        raise HTTPException(422, "Invalid hospital status transition")
    active = new_status == "approved"
    updated = _db().hospitals.find_one_and_update(
        {"_id": hospital_id, "status": {"$ne": "archived"}},
        {"$set": {
            "status": new_status,
            "active": active,
            "status_reason": reason.strip(),
            "reviewed_by": user["sub"],
            "reviewed_at": _now(),
            "updated_at": _now(),
        }},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(404, "Hospital not found")

    recipient = updated.get("admin_email") or updated.get("email")
    if recipient and "@" in recipient:
        tpl = "hospital_approved" if new_status == "approved" else "hospital_rejected"
        send_email_notification(
            recipient,
            tpl,
            {"hospital_name": updated["name"], "city": updated.get("city", ""), "status": new_status, "reason": reason or "Updated by administrator"},
            hospital_id=hospital_id,
            actor_uid=user["sub"],
        )

    log_audit(_db(), user, f"hospital_{new_status}", "hospital", hospital_id, details=reason or new_status)
    updated.pop("_id", None)
    return updated


def archive_hospital(user: dict, hospital_id: str) -> dict:
    if user.get("role") != "super_admin":
        raise HTTPException(403, "Only Platform Super Admin can archive hospitals")
    res = _db().hospitals.update_one(
        {"_id": hospital_id},
        {"$set": {"status": "archived", "active": False, "archived_at": _now()}},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Hospital not found")
    log_audit(_db(), user, "archive_hospital", "hospital", hospital_id)
    return {"id": hospital_id, "status": "archived"}


def get_hospital_stats(user: dict, hospital_id: str) -> dict:
    resolve_hospital_scope(user, hospital_id)
    scope = {"hospital_id": hospital_id}
    appt_scope = {**scope, "status": {"$ne": "available"}}
    total_beds = _db().beds.count_documents(scope)
    occupied_beds = _db().beds.count_documents({**scope, "status": "occupied"})
    return {
        "hospital_id": hospital_id,
        "departments": _db().departments.count_documents({**scope, "status": "active"}),
        "doctors": _db().doctors.count_documents({**scope, "status": "active"}),
        "staff": _db().staff_directory.count_documents({**scope, "status": "active"}),
        "appointments_total": _db().appointment_slots.count_documents(appt_scope),
        "appointments_booked": _db().appointment_slots.count_documents({**scope, "status": "booked"}),
        "queue_waiting": _db().queue_entries.count_documents({**scope, "status": "waiting"})
        + _db().appointment_slots.count_documents({**scope, "status": "checked_in"}),
        "beds_total": total_beds,
        "beds_occupied": occupied_beds,
        "bed_occupancy_pct": round((occupied_beds / total_beds) * 100, 1) if total_beds else 0.0,
    }


# ---------------------------------------------------------------------------
# 2. Departments
# ---------------------------------------------------------------------------

def list_departments(user: dict, hospital_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {"status": {"$ne": "archived"}}
    if hid:
        q["hospital_id"] = hid
    rows = clean(_db().departments.find(q, {"_id": 0}).sort("name", 1).limit(500))
    for d in rows:
        d["doctor_count"] = _db().doctors.count_documents({
            "hospital_id": d["hospital_id"],
            "$or": [{"department_id": d["id"]}, {"department_name": d["name"]}],
            "status": {"$ne": "archived"},
        })
        d["queue_waiting"] = _db().queue_entries.count_documents({
            "hospital_id": d["hospital_id"],
            "department": d["name"],
            "status": "waiting",
        })
    return rows


def create_department(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    name = data["name"].strip()
    if _db().departments.find_one({"hospital_id": hid, "name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}, "status": {"$ne": "archived"}}):
        raise HTTPException(409, "Department with this name already exists in the hospital")
    did = uuid.uuid4().hex
    code = (data.get("code") or re.sub(r"[^A-Z0-9]", "", name.upper())[:6] or "DEPT").upper()
    doc = {
        "_id": did,
        "id": did,
        "hospital_id": hid,
        "name": name,
        "code": code,
        "description": data.get("description", "").strip(),
        "head_doctor_id": data.get("head_doctor_id") or "",
        "floor": data.get("floor", "Ground").strip(),
        "room_numbers": data.get("room_numbers") or [],
        "consultation_fee": float(data.get("consultation_fee", 500)),
        "status": "active",
        "created_at": _now(),
        "updated_at": _now(),
    }
    _db().departments.insert_one(doc)
    _sync_hospital_departments(hid)
    log_audit(_db(), user, "create_department", "department", did, details=name)
    doc.pop("_id", None)
    return doc


def update_department(user: dict, department_id: str, data: dict[str, Any]) -> dict:
    existing = _db().departments.find_one({"_id": department_id, "status": {"$ne": "archived"}})
    if not existing:
        raise HTTPException(404, "Department not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    updates = {k: v for k, v in data.items() if k in {"name", "code", "description", "head_doctor_id", "floor", "room_numbers", "consultation_fee", "status"} and v is not None}
    updates["updated_at"] = _now()
    updated = _db().departments.find_one_and_update(
        {"_id": department_id},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    _sync_hospital_departments(existing["hospital_id"])
    log_audit(_db(), user, "update_department", "department", department_id)
    updated.pop("_id", None)
    return updated


def archive_department(user: dict, department_id: str) -> dict:
    existing = _db().departments.find_one({"_id": department_id})
    if not existing:
        raise HTTPException(404, "Department not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().departments.update_one({"_id": department_id}, {"$set": {"status": "archived", "updated_at": _now()}})
    _sync_hospital_departments(existing["hospital_id"])
    log_audit(_db(), user, "archive_department", "department", department_id)
    return {"id": department_id, "status": "archived"}


# ---------------------------------------------------------------------------
# 3. Doctors, Verification, Assignments & Non-Overlapping Schedules
# ---------------------------------------------------------------------------

def list_doctors(
    user: dict,
    *,
    hospital_id: str | None = None,
    department: str | None = None,
    verification_status: str | None = None,
    status: str | None = None,
    search: str | None = None,
) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {"status": {"$ne": "archived"}}
    if hid:
        q["$or"] = [{"hospital_id": hid}, {"hospital_ids": hid}]
    if department:
        q["department_name"] = {"$regex": re.escape(department.strip()), "$options": "i"}
    if verification_status and verification_status != "all":
        q["verification_status"] = verification_status
    if status and status != "all":
        q["status"] = status
    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        q["$and"] = q.get("$and", []) + [{"$or": [{"full_name": rx}, {"email": rx}, {"specialization": rx}, {"license_number": rx}]}]

    rows = clean(_db().doctors.find(q, {"_id": 0}).sort("full_name", 1).limit(500))
    # Also surface Firebase doctor workspace accounts not yet cloned into db.doctors
    existing_emails = {r.get("email", "").lower() for r in rows}
    user_q: dict[str, Any] = {"role": "doctor", "disabled": {"$ne": True}}
    if hid:
        user_q["hospital_id"] = hid
    for u in _db().users.find(user_q, {"_id": 0, "id": 1, "email": 1, "full_name": 1, "hospital_id": 1}):
        if u["email"].lower() not in existing_emails:
            rows.append({
                "id": u["id"],
                "user_id": u["id"],
                "hospital_id": u.get("hospital_id"),
                "hospital_ids": [u["hospital_id"]] if u.get("hospital_id") else [],
                "full_name": u.get("full_name") or u["email"],
                "email": u["email"],
                "specialization": "General Medicine",
                "department_name": "General",
                "verification_status": "verified",
                "status": "active",
                "avg_consultation_min": 15,
            })
    return rows


def create_doctor(user: dict, data: dict[str, Any], base_url: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    email = data["email"].strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Valid doctor email required")
    if _db().doctors.find_one({"email": email, "status": {"$ne": "archived"}}):
        raise HTTPException(409, "A doctor profile already exists for this email")

    hospital = _db().hospitals.find_one({"_id": hid})
    dept_name = data.get("department_name", "General").strip() or "General"
    dept_id = data.get("department_id", "")
    if dept_id:
        dept = _db().departments.find_one({"_id": dept_id, "hospital_id": hid})
        if dept:
            dept_name = dept["name"]

    doc_id = uuid.uuid4().hex
    existing_user = _db().users.find_one({"email": email})
    linked_uid = existing_user["id"] if existing_user else None

    doctor_doc = {
        "_id": doc_id,
        "id": doc_id,
        "user_id": linked_uid,
        "hospital_id": hid,
        "hospital_ids": [hid],
        "full_name": data["full_name"].strip(),
        "email": email,
        "phone": data.get("phone", "").strip(),
        "specialization": data.get("specialization", "General Medicine").strip(),
        "department_id": dept_id,
        "department_name": dept_name,
        "qualification": data.get("qualification", "MBBS, MD").strip(),
        "experience_years": int(data.get("experience_years", 3)),
        "license_number": data.get("license_number", "").strip(),
        "consultation_fee": float(data.get("consultation_fee", 500)),
        "avg_consultation_min": int(data.get("avg_consultation_min", 15)),
        "bio": data.get("bio", "").strip(),
        "verification_status": "verified" if user.get("role") == "super_admin" else "pending",
        "email_verified": False,
        "status": "active",
        "created_by": user["sub"],
        "created_at": _now(),
        "updated_at": _now(),
    }
    _db().doctors.insert_one(doctor_doc)
    _db().doctor_assignments.insert_one({
        "_id": f"{doc_id}:{hid}",
        "id": f"{doc_id}:{hid}",
        "doctor_id": doc_id,
        "hospital_id": hid,
        "department_id": dept_id,
        "department_name": dept_name,
        "is_primary": True,
        "status": "active",
        "assigned_at": _now(),
    })

    # Provision workspace login invitation + verification link if account doesn't exist yet
    invite_url = _create_invite_url(
        email, "doctor", hid, base_url,
        full_name=doctor_doc["full_name"], specialization=doctor_doc["specialization"],
    )
    email_res = send_email_notification(
        email,
        "doctor_invited",
        {
            "hospital_name": hospital["name"] if hospital else "HealthVerse Partner",
            "specialization": doctor_doc["specialization"],
            "invite_url": invite_url,
        },
        hospital_id=hid,
        actor_uid=user["sub"],
    )
    _db().doctors.update_one({"_id": doc_id}, {"$set": {"invite_email_status": email_res["status"]}})
    doctor_doc["invite_email_status"] = email_res["status"]
    log_audit(_db(), user, "create_doctor", "doctor", doc_id, details=f"hospital={hid} email={email_res['status']}")
    doctor_doc.pop("_id", None)
    return doctor_doc


def resend_doctor_invite(user: dict, doctor_id: str, base_url: str | None = None) -> dict:
    doc = _db().doctors.find_one({"_id": doctor_id, "status": {"$ne": "archived"}})
    if not doc:
        raise HTTPException(404, "Doctor profile not found")
    hid = resolve_hospital_scope(user, doc["hospital_id"])
    hospital = _db().hospitals.find_one({"_id": hid})
    invite_url = _create_invite_url(
        doc["email"], "doctor", hid or doc["hospital_id"], base_url,
        full_name=doc.get("full_name", ""), specialization=doc.get("specialization", ""),
    )
    email_res = send_email_notification(
        doc["email"],
        "doctor_invited",
        {
            "hospital_name": (hospital or {}).get("name", "HealthVerse Partner"),
            "specialization": doc.get("specialization", "Medicine"),
            "invite_url": invite_url,
        },
        hospital_id=hid,
        actor_uid=user["sub"],
    )
    _db().doctors.update_one({"_id": doctor_id}, {"$set": {"invite_email_status": email_res["status"], "updated_at": _now()}})
    log_audit(_db(), user, "resend_doctor_invite", "doctor", doctor_id, details=email_res["status"])
    return {"id": doctor_id, "email": doc["email"], "status": email_res["status"]}


def update_doctor(user: dict, doctor_id: str, data: dict[str, Any]) -> dict:
    existing = _db().doctors.find_one({"_id": doctor_id})
    if not existing:
        raise HTTPException(404, "Doctor profile not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    allowed = {"full_name", "phone", "specialization", "department_id", "department_name", "qualification", "experience_years", "license_number", "consultation_fee", "avg_consultation_min", "bio", "status"}
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    updates["updated_at"] = _now()
    updated = _db().doctors.find_one_and_update({"_id": doctor_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "update_doctor", "doctor", doctor_id)
    updated.pop("_id", None)
    return updated


def archive_doctor(user: dict, doctor_id: str) -> dict:
    existing = _db().doctors.find_one({"_id": doctor_id})
    if not existing:
        raise HTTPException(404, "Doctor profile not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().doctors.update_one({"_id": doctor_id}, {"$set": {"status": "archived", "updated_at": _now()}})
    log_audit(_db(), user, "archive_doctor", "doctor", doctor_id)
    return {"id": doctor_id, "status": "archived"}


def verify_doctor(user: dict, doctor_id: str, decision: str, note: str = "") -> dict:
    existing = _db().doctors.find_one({"_id": doctor_id})
    if not existing:
        raise HTTPException(404, "Doctor profile not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    if decision not in {"verified", "rejected", "pending"}:
        raise HTTPException(422, "Invalid verification status")
    updated = _db().doctors.find_one_and_update(
        {"_id": doctor_id},
        {"$set": {
            "verification_status": decision,
            "verification_note": note.strip(),
            "verified_by": user["sub"],
            "verified_at": _now(),
            "updated_at": _now(),
        }},
        return_document=ReturnDocument.AFTER,
    )
    log_audit(_db(), user, f"doctor_{decision}", "doctor", doctor_id, details=note)
    updated.pop("_id", None)
    return updated


def assign_doctor_hospital(user: dict, doctor_id: str, hospital_id: str, department_name: str, is_primary: bool = False) -> dict:
    hid = resolve_hospital_scope(user, hospital_id, required_for_super=True)
    assert hid is not None
    doctor = _db().doctors.find_one({"_id": doctor_id})
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    assignment_id = f"{doctor_id}:{hid}"
    doc = {
        "_id": assignment_id,
        "id": assignment_id,
        "doctor_id": doctor_id,
        "hospital_id": hid,
        "department_name": department_name.strip(),
        "is_primary": is_primary,
        "status": "active",
        "assigned_at": _now(),
    }
    _db().doctor_assignments.update_one({"_id": assignment_id}, {"$set": doc}, upsert=True)
    _db().doctors.update_one({"_id": doctor_id}, {"$addToSet": {"hospital_ids": hid}, "$set": {"updated_at": _now()}})
    log_audit(_db(), user, "assign_doctor", "doctor", doctor_id, details=f"hospital={hid}")
    doc.pop("_id", None)
    return doc


def _time_to_min(hhmm: str) -> int:
    m = re.fullmatch(r"(\d{2}):(\d{2})", hhmm.strip())
    if not m:
        raise HTTPException(422, f"Invalid time format '{hhmm}', expected HH:MM")
    h, mn = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mn <= 59):
        raise HTTPException(422, f"Out-of-range time '{hhmm}'")
    return h * 60 + mn


def list_doctor_schedules(user: dict, *, hospital_id: str | None = None, doctor_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {"status": {"$ne": "cancelled"}}
    if hid:
        q["hospital_id"] = hid
    if doctor_id:
        q["doctor_id"] = doctor_id
    return clean(_db().doctor_schedules.find(q, {"_id": 0}).sort([("day_of_week", 1), ("start_time", 1)]).limit(500))


def create_doctor_schedule(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    doctor_id = data["doctor_id"]
    doctor = _db().doctors.find_one({"_id": doctor_id}) or _db().users.find_one({"id": doctor_id, "role": "doctor"})
    if not doctor:
        raise HTTPException(404, "Doctor not found")

    day = data["day_of_week"].strip().lower()
    if day not in {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}:
        raise HTTPException(422, "Invalid day_of_week")

    start_m = _time_to_min(data["start_time"])
    end_m = _time_to_min(data["end_time"])
    if end_m <= start_m:
        raise HTTPException(422, "end_time must be after start_time")

    # Enforce no overlapping active schedules for the doctor on the same weekday (even across hospitals)
    existing = _db().doctor_schedules.find({
        "doctor_id": doctor_id,
        "day_of_week": day,
        "status": {"$in": ["active", "leave"]},
    })
    for row in existing:
        ex_s = _time_to_min(row["start_time"])
        ex_e = _time_to_min(row["end_time"])
        if start_m < ex_e and end_m > ex_s:
            raise HTTPException(409, f"Schedule overlaps with existing shift ({row['start_time']}-{row['end_time']} on {day})")

    sid = uuid.uuid4().hex
    sched = {
        "_id": sid,
        "id": sid,
        "doctor_id": doctor_id,
        "doctor_name": doctor.get("full_name") or doctor.get("email", "Doctor"),
        "hospital_id": hid,
        "department_name": data.get("department_name") or doctor.get("department_name", "General"),
        "day_of_week": day,
        "start_time": data["start_time"].strip(),
        "end_time": data["end_time"].strip(),
        "slot_duration_min": int(data.get("slot_duration_min", 15)),
        "max_patients": int(data.get("max_patients", max(1, (end_m - start_m) // int(data.get("slot_duration_min", 15))))),
        "room_number": data.get("room_number", "").strip(),
        "status": "active",
        "leave_dates": [],
        "created_at": _now(),
    }
    _db().doctor_schedules.insert_one(sched)
    log_audit(_db(), user, "create_schedule", "doctor_schedule", sid, details=f"doctor={doctor_id} {day}")
    sched.pop("_id", None)
    return sched


def update_doctor_schedule(user: dict, schedule_id: str, data: dict[str, Any]) -> dict:
    existing = _db().doctor_schedules.find_one({"_id": schedule_id})
    if not existing:
        raise HTTPException(404, "Schedule not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    day = (data.get("day_of_week") or existing["day_of_week"]).strip().lower()
    start_t = (data.get("start_time") or existing["start_time"]).strip()
    end_t = (data.get("end_time") or existing["end_time"]).strip()
    start_m, end_m = _time_to_min(start_t), _time_to_min(end_t)
    if end_m <= start_m:
        raise HTTPException(422, "end_time must be after start_time")
    for row in _db().doctor_schedules.find({"doctor_id": existing["doctor_id"], "day_of_week": day, "status": {"$in": ["active", "leave"]}, "_id": {"$ne": schedule_id}}):
        if start_m < _time_to_min(row["end_time"]) and end_m > _time_to_min(row["start_time"]):
            raise HTTPException(409, f"Schedule overlaps with existing shift ({row['start_time']}-{row['end_time']} on {day})")
    updates = {
        "day_of_week": day,
        "start_time": start_t,
        "end_time": end_t,
        "department_name": data.get("department_name") or existing["department_name"],
        "slot_duration_min": int(data.get("slot_duration_min") or existing["slot_duration_min"]),
        "room_number": data["room_number"].strip() if data.get("room_number") is not None else existing.get("room_number", ""),
        "updated_at": _now(),
    }
    updated = _db().doctor_schedules.find_one_and_update({"_id": schedule_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "update_schedule", "doctor_schedule", schedule_id)
    updated.pop("_id", None)
    return updated


def delete_doctor_schedule(user: dict, schedule_id: str) -> dict:
    existing = _db().doctor_schedules.find_one({"_id": schedule_id})
    if not existing:
        raise HTTPException(404, "Schedule not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().doctor_schedules.update_one({"_id": schedule_id}, {"$set": {"status": "cancelled", "updated_at": _now()}})
    log_audit(_db(), user, "delete_schedule", "doctor_schedule", schedule_id)
    return {"id": schedule_id, "status": "cancelled"}


def list_leave_requests(user: dict, hospital_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q = {"hospital_id": hid} if hid else {}
    return clean(_db().leave_requests.find(q, {"_id": 0}).sort("created_at", -1).limit(200))


def review_leave_request(user: dict, leave_id: str, decision: str, note: str = "") -> dict:
    existing = _db().leave_requests.find_one({"_id": leave_id})
    if not existing:
        raise HTTPException(404, "Leave request not found")
    resolve_hospital_scope(user, existing.get("hospital_id"))
    if decision not in {"approved", "rejected"}:
        raise HTTPException(422, "Leave decision must be approved or rejected")
    updated = _db().leave_requests.find_one_and_update(
        {"_id": leave_id},
        {"$set": {"status": decision, "review_note": note.strip(), "reviewed_by": user["sub"], "reviewed_at": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    if decision == "approved":
        _db().doctor_schedules.update_many(
            {"doctor_id": existing["doctor_id"], "hospital_id": existing.get("hospital_id")},
            {"$set": {"status": "leave", "updated_at": _now()}},
        )
    _db().doctor_notifications.insert_one({
        "_id": uuid.uuid4().hex,
        "id": uuid.uuid4().hex,
        "doctor_uid": existing["doctor_id"],
        "hospital_id": existing.get("hospital_id"),
        "category": "schedule",
        "title": f"Leave request {decision}",
        "message": f"Dates {existing['start_date']} to {existing['end_date']} marked {decision}.",
        "read": False,
        "created_at": _now(),
    })
    log_audit(_db(), user, f"leave_{decision}", "leave_request", leave_id)
    updated.pop("_id", None)
    return updated


def mark_doctor_leave(user: dict, schedule_id: str, leave_date: str | None = None, status: str = "leave") -> dict:
    existing = _db().doctor_schedules.find_one({"_id": schedule_id})
    if not existing:
        raise HTTPException(404, "Schedule not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    update_doc: dict[str, Any] = {"$set": {"status": status, "updated_at": _now()}}
    if leave_date:
        update_doc["$addToSet"] = {"leave_dates": leave_date.strip()}
    updated = _db().doctor_schedules.find_one_and_update({"_id": schedule_id}, update_doc, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "update_doctor_leave", "doctor_schedule", schedule_id, details=status)
    updated.pop("_id", None)
    return updated


def check_doctor_availability(user: dict, hospital_id: str | None = None, doctor_id: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    scheds = list_doctor_schedules(user, hospital_id=hid, doctor_id=doctor_id)
    slot_q: dict[str, Any] = {"status": "available", "scheduled_at": {"$gt": _now()}}
    if hid:
        slot_q["hospital_id"] = hid
    if doctor_id:
        slot_q["doctor_id"] = doctor_id
    open_slots = clean(_db().appointment_slots.find(slot_q, {"_id": 0}).sort("scheduled_at", 1).limit(100))
    return {"schedules": scheds, "available_slots": open_slots}


# ---------------------------------------------------------------------------
# 4. Staff & RBAC Permissions
# ---------------------------------------------------------------------------

def list_staff(user: dict, hospital_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {"status": {"$ne": "archived"}}
    if hid:
        q["hospital_id"] = hid
    rows = clean(_db().staff_directory.find(q, {"_id": 0}).sort("full_name", 1).limit(500))
    seen_emails = {r.get("email", "").lower() for r in rows}
    user_q: dict[str, Any] = {"role": {"$in": ["admin", "doctor"]}}
    if hid:
        user_q["hospital_id"] = hid
    for u in _db().users.find(user_q, {"_id": 0, "id": 1, "email": 1, "full_name": 1, "role": 1, "hospital_id": 1, "disabled": 1}):
        if u["email"].lower() not in seen_emails:
            rows.append({
                "id": u["id"],
                "hospital_id": u.get("hospital_id"),
                "full_name": u.get("full_name") or u["email"],
                "email": u["email"],
                "role": u["role"],
                "department": "Administration" if u["role"] == "admin" else "Clinical",
                "status": "inactive" if u.get("disabled") else "active",
                "permissions": DEFAULT_ROLE_PERMISSIONS.get(u["role"], {}).get("permissions", []),
            })
    return rows


def create_staff(user: dict, data: dict[str, Any], base_url: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    role = data["role"].strip().lower()
    if role == "super_admin" and user.get("role") != "super_admin":
        raise HTTPException(403, "Only Super Admin can grant super_admin role")
    if role not in DEFAULT_ROLE_PERMISSIONS:
        raise HTTPException(422, f"Unsupported staff role '{role}'")
    email = data["email"].strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Valid staff email required")
    if _db().staff_directory.find_one({"hospital_id": hid, "email": email, "status": {"$ne": "archived"}}):
        raise HTTPException(409, "Staff member already exists in this hospital")

    sid = uuid.uuid4().hex
    perms = data.get("permissions") or DEFAULT_ROLE_PERMISSIONS[role]["permissions"]
    staff_doc = {
        "_id": sid,
        "id": sid,
        "hospital_id": hid,
        "full_name": data["full_name"].strip(),
        "email": email,
        "phone": data.get("phone", "").strip(),
        "role": role,
        "department": data.get("department", "Operations").strip(),
        "shift": data.get("shift", "Day (08:00-16:00)").strip(),
        "permissions": perms,
        "status": "active",
        "created_by": user["sub"],
        "created_at": _now(),
        "updated_at": _now(),
    }
    _db().staff_directory.insert_one(staff_doc)

    # Sync Firebase portal login invite + dynamic link if portal role ("admin" or "doctor") and no user exists yet
    hospital = _db().hospitals.find_one({"_id": hid})
    invite_url = _create_invite_url(email, role, hid, base_url, full_name=staff_doc["full_name"]) if role in {"admin", "doctor"} else ""
    email_res = send_email_notification(
        email,
        "staff_invited",
        {
            "role": DEFAULT_ROLE_PERMISSIONS[role]["label"],
            "hospital_name": hospital["name"] if hospital else "HealthVerse Partner",
            "invite_url": invite_url or ((base_url or "http://localhost:5173").rstrip("/") + "/login"),
        },
        hospital_id=hid,
        actor_uid=user["sub"],
    )
    staff_doc["invite_email_status"] = email_res["status"]
    log_audit(_db(), user, "create_staff", "staff", sid, details=f"role={role}")
    staff_doc.pop("_id", None)
    return staff_doc


def update_staff(user: dict, staff_id: str, data: dict[str, Any]) -> dict:
    existing = _db().staff_directory.find_one({"_id": staff_id})
    if not existing:
        raise HTTPException(404, "Staff member not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    updates = {k: v for k, v in data.items() if k in {"full_name", "phone", "role", "department", "shift", "permissions", "status"} and v is not None}
    if "role" in updates and updates["role"] not in DEFAULT_ROLE_PERMISSIONS:
        raise HTTPException(422, "Invalid staff role")
    updates["updated_at"] = _now()
    updated = _db().staff_directory.find_one_and_update({"_id": staff_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "update_staff", "staff", staff_id)
    updated.pop("_id", None)
    return updated


def archive_staff(user: dict, staff_id: str) -> dict:
    existing = _db().staff_directory.find_one({"_id": staff_id})
    if not existing:
        raise HTTPException(404, "Staff member not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().staff_directory.update_one({"_id": staff_id}, {"$set": {"status": "archived", "updated_at": _now()}})
    log_audit(_db(), user, "archive_staff", "staff", staff_id)
    return {"id": staff_id, "status": "archived"}


def resend_staff_invite(user: dict, staff_id: str, base_url: str | None = None) -> dict:
    staff = _db().staff_directory.find_one({"_id": staff_id, "status": {"$ne": "archived"}})
    if not staff:
        raise HTTPException(404, "Staff member not found")
    hid = resolve_hospital_scope(user, staff["hospital_id"])
    hospital = _db().hospitals.find_one({"_id": hid})
    role = staff.get("role", "staff")
    invite_url = refresh_invite_url_for_email(
        staff["email"],
        hospital_id=hid,
        base_url=base_url,
        template_key="staff_invited",
    )
    email_res = send_email_notification(
        staff["email"],
        "staff_invited",
        {
            "role": DEFAULT_ROLE_PERMISSIONS.get(role, {}).get("label", role),
            "hospital_name": (hospital or {}).get("name", "HealthVerse Partner"),
            "invite_url": invite_url,
        },
        hospital_id=hid,
        actor_uid=user["sub"],
    )
    _db().staff_directory.update_one({"_id": staff_id}, {"$set": {"invite_email_status": email_res["status"], "updated_at": _now()}})
    log_audit(_db(), user, "resend_staff_invite", "staff", staff_id, details=email_res["status"])
    return {"id": staff_id, "email": staff["email"], "status": email_res["status"]}


def get_role_permissions_matrix(user: dict, hospital_id: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    custom = clean(_db().role_policies.find({"hospital_id": hid or "__platform__"}, {"_id": 0}))
    merged = {k: dict(v) for k, v in DEFAULT_ROLE_PERMISSIONS.items()}
    for c in custom:
        if c["role"] in merged:
            merged[c["role"]]["permissions"] = c["permissions"]
    return {"hospital_id": hid, "roles": merged}


def update_role_permissions(user: dict, role: str, permissions: list[str], hospital_id: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, hospital_id)
    if role not in DEFAULT_ROLE_PERMISSIONS:
        raise HTTPException(422, "Unknown role")
    key_hid = hid or "__platform__"
    _db().role_policies.update_one(
        {"_id": f"{key_hid}:{role}"},
        {"$set": {"id": f"{key_hid}:{role}", "hospital_id": key_hid, "role": role, "permissions": permissions, "updated_at": _now()}},
        upsert=True,
    )
    log_audit(_db(), user, "update_role_permissions", "role_policy", role, details=f"hospital={key_hid}")
    return {"role": role, "hospital_id": hid, "permissions": permissions}


# ---------------------------------------------------------------------------
# 5. Operational Patient Directory & Consent-Safe Access Requests (Zero Medical Leaks)
# ---------------------------------------------------------------------------

def list_operational_patients(user: dict, *, hospital_id: str | None = None, search: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {"status": {"$ne": "archived"}}
    if hid:
        # Operational walk-in registrations at this hospital OR patients with appointments at this hospital
        slot_pids = _db().appointment_slots.distinct("patient_id", {"hospital_id": hid, "patient_id": {"$exists": True, "$ne": None}})
        q["$or"] = [{"hospital_id": hid}, {"patient_id": {"$in": slot_pids}}, {"id": {"$in": slot_pids}}]
    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        q["$and"] = q.get("$and", []) + [{"$or": [{"full_name": rx}, {"patient_code": rx}, {"phone": rx}, {"email": rx}]}]

    rows = clean(_db().operational_patients.find(q, {"_id": 0}).sort("created_at", -1).limit(300))
    # Summarize operational visit counts ONLY (no clinical notes/labs/diagnoses!)
    for p in rows:
        pid = p.get("patient_id") or p["id"]
        slot_filter: dict[str, Any] = {"patient_id": pid}
        if hid:
            slot_filter["hospital_id"] = hid
        p["appointment_count"] = _db().appointment_slots.count_documents(slot_filter)
    return rows


def register_walkin_patient(user: dict, data: dict[str, Any], base_url: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    year = datetime.now(timezone.utc).year
    seq = _next_sequence(f"patient_code:{year}")
    pid = uuid.uuid4().hex
    email = data.get("email", "").strip().lower()
    doc = {
        "_id": pid,
        "id": pid,
        "patient_id": pid,
        "patient_code": f"PAT-{year}-{seq:04d}",
        "hospital_id": hid,
        "full_name": data["full_name"].strip(),
        "age": int(data.get("age", 30)),
        "gender": data.get("gender", "unspecified").strip(),
        "phone": data.get("phone", "").strip(),
        "email": email,
        "email_verified": False,
        "address": data.get("address", "").strip(),
        "emergency_contact_name": data.get("emergency_contact_name", "").strip(),
        "emergency_contact_phone": data.get("emergency_contact_phone", "").strip(),
        "blood_group": data.get("blood_group", "").strip(),
        "status": "active",
        "created_by": user["sub"],
        "created_at": _now(),
        "updated_at": _now(),
    }
    _db().operational_patients.insert_one(doc)
    if email and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        hospital = _db().hospitals.find_one({"_id": hid}, {"name": 1})
        invite_url = _create_invite_url(email, "patient", hid, base_url, full_name=doc["full_name"])
        email_res = send_email_notification(
            email,
            "patient_invited",
            {
                "patient_name": doc["full_name"],
                "hospital_name": (hospital or {}).get("name", "HealthVerse Partner"),
                "invite_url": invite_url,
            },
            hospital_id=hid,
            actor_uid=user["sub"],
        )
        _db().operational_patients.update_one({"_id": pid}, {"$set": {"invite_email_status": email_res["status"]}})
        doc["invite_email_status"] = email_res["status"]
    log_audit(_db(), user, "register_walkin_patient", "operational_patient", pid, details=doc["patient_code"])
    doc.pop("_id", None)
    return doc


def update_operational_patient(user: dict, patient_id: str, data: dict[str, Any]) -> dict:
    existing = _db().operational_patients.find_one({"_id": patient_id, "status": {"$ne": "archived"}})
    if not existing:
        raise HTTPException(404, "Patient record not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    allowed = {"full_name", "age", "gender", "phone", "email", "address", "emergency_contact_name", "emergency_contact_phone", "blood_group", "status"}
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    updates["updated_at"] = _now()
    updated = _db().operational_patients.find_one_and_update({"_id": patient_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "update_patient", "operational_patient", patient_id)
    updated.pop("_id", None)
    return updated


def archive_operational_patient(user: dict, patient_id: str) -> dict:
    existing = _db().operational_patients.find_one({"_id": patient_id})
    if not existing:
        raise HTTPException(404, "Patient record not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().operational_patients.update_one({"_id": patient_id}, {"$set": {"status": "archived", "updated_at": _now()}})
    log_audit(_db(), user, "archive_patient", "operational_patient", patient_id)
    return {"id": patient_id, "status": "archived"}


def list_patient_operational_appointments(user: dict, patient_id: str, hospital_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {"patient_id": patient_id, "status": {"$ne": "available"}}
    if hid:
        q["hospital_id"] = hid
    # Strictly omit consultation_note & patient clinical payloads
    return clean(_db().appointment_slots.find(q, {"_id": 0, "consultation_note": 0}).sort("scheduled_at", -1).limit(100))


def list_access_requests(user: dict, hospital_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q = {"hospital_id": hid} if hid else {}
    return clean(_db().patient_access_requests.find(q, {"_id": 0}).sort("created_at", -1).limit(200))


def create_access_request(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    req_id = uuid.uuid4().hex
    doc = {
        "_id": req_id,
        "id": req_id,
        "hospital_id": hid,
        "patient_id": data["patient_id"].strip(),
        "doctor_email": data["doctor_email"].strip().lower(),
        "reason": data.get("reason", "Continuity of care review").strip(),
        "status": "pending_patient_consent",
        "requested_by": user["sub"],
        "created_at": _now(),
    }
    _db().patient_access_requests.insert_one(doc)
    log_audit(_db(), user, "create_access_request", "patient", doc["patient_id"], details=f"doctor={doc['doctor_email']}")
    doc.pop("_id", None)
    return doc


# ---------------------------------------------------------------------------
# 6. Appointments & Live Queue Command + ML Wait Prediction + SimPy
# ---------------------------------------------------------------------------

def list_appointments(
    user: dict,
    *,
    hospital_id: str | None = None,
    status: str | None = None,
    department: str | None = None,
    doctor_id: str | None = None,
    search: str | None = None,
) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {"status": {"$ne": "available"}}
    if hid:
        q["hospital_id"] = hid
    if status and status != "all":
        q["status"] = status
    if department and department != "all":
        q["department"] = department
    if doctor_id and doctor_id != "all":
        q["doctor_id"] = doctor_id
    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        q["$or"] = [{"reference": rx}, {"doctor_name": rx}, {"department": rx}, {"patient_name": rx}]
    return clean(_db().appointment_slots.find(q, {"_id": 0, "consultation_note": 0, "patient_id": 0}).sort("scheduled_at", -1).limit(300))


def book_admin_appointment(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    doctor_id = data["doctor_id"].strip()
    doctor = _db().doctors.find_one({"_id": doctor_id}) or _db().users.find_one({"id": doctor_id, "role": "doctor"})
    if not doctor:
        raise HTTPException(404, "Doctor not found")

    scheduled_at = data["scheduled_at"].strip()
    slot_key = f"{doctor.get('user_id') or doctor_id}:{scheduled_at}"
    if _db().appointment_slots.find_one({"_id": slot_key, "status": {"$in": ["booked", "checked_in", "in_consultation"]}}):
        raise HTTPException(409, "Doctor already has an appointment booked at this exact time")

    ref = f"APT-{uuid.uuid4().hex[:8].upper()}"
    slot_doc = {
        "_id": slot_key,
        "id": slot_key,
        "hospital_id": hid,
        "doctor_id": doctor.get("user_id") or doctor_id,
        "doctor_profile_id": doctor_id,
        "doctor_name": doctor.get("full_name") or doctor.get("email", "Doctor"),
        "department": data.get("department") or doctor.get("department_name", "General"),
        "scheduled_at": scheduled_at,
        "patient_id": data.get("patient_id") or f"WALKIN-{uuid.uuid4().hex[:6]}",
        "patient_name": data.get("patient_name", "Registered Patient").strip(),
        "patient_email": data.get("patient_email", "").strip().lower(),
        "reason": data.get("reason", "OPD Consultation").strip(),
        "status": "booked",
        "reference": ref,
        "booked_at": _now(),
        "booked_by": user["sub"],
    }
    _db().appointment_slots.replace_one({"_id": slot_key}, slot_doc, upsert=True)

    if slot_doc["patient_email"] and "@" in slot_doc["patient_email"]:
        hospital = _db().hospitals.find_one({"_id": hid})
        send_email_notification(
            slot_doc["patient_email"],
            "appointment_confirmed",
            {
                "doctor_name": slot_doc["doctor_name"],
                "department": slot_doc["department"],
                "hospital_name": hospital["name"] if hospital else "HealthVerse Partner",
                "scheduled_at": scheduled_at,
                "reference": ref,
            },
            hospital_id=hid,
            actor_uid=user["sub"],
        )

    log_audit(_db(), user, "admin_book_appointment", "appointment_slot", slot_key, details=ref)
    return {k: v for k, v in slot_doc.items() if k not in {"_id", "patient_id", "consultation_note"}}


def transition_appointment(user: dict, slot_id: str, action: str, new_scheduled_at: str | None = None) -> dict:
    existing = _db().appointment_slots.find_one({"_id": slot_id})
    if not existing:
        raise HTTPException(404, "Appointment slot not found")
    hid = resolve_hospital_scope(user, existing["hospital_id"])

    if action == "reschedule":
        if not new_scheduled_at:
            raise HTTPException(422, "new_scheduled_at required for reschedule")
        conflict = _db().appointment_slots.find_one({
            "doctor_id": existing["doctor_id"],
            "scheduled_at": new_scheduled_at.strip(),
            "status": {"$in": ["booked", "checked_in", "in_consultation"]},
        })
        if conflict:
            raise HTTPException(409, "Doctor already has an appointment at the new time")
        updated = _db().appointment_slots.find_one_and_update(
            {"_id": slot_id},
            {"$set": {"scheduled_at": new_scheduled_at.strip(), "rescheduled_at": _now(), "status": "booked"}},
            return_document=ReturnDocument.AFTER,
        )
    else:
        status_map = {
            "confirm": ("booked", "confirmed_at"),
            "checked_in": ("checked_in", "checked_in_at"),
            "in_consultation": ("in_consultation", "service_started_at"),
            "completed": ("completed", "service_completed_at"),
            "cancelled": ("cancelled", "cancelled_at"),
            "no_show": ("no_show", "no_show_at"),
        }
        if action not in status_map:
            raise HTTPException(422, "Unsupported appointment action")
        target_status, stamp = status_map[action]
        updated = _db().appointment_slots.find_one_and_update(
            {"_id": slot_id},
            {"$set": {"status": target_status, stamp: _now()}},
            return_document=ReturnDocument.AFTER,
        )
        if action == "checked_in":
            # Ensure patient appears in unified live queue board too
            create_walkin_queue_entry(
                user,
                {
                    "hospital_id": hid,
                    "department": existing.get("department", "General"),
                    "doctor_id": existing.get("doctor_id"),
                    "doctor_name": existing.get("doctor_name"),
                    "patient_name": existing.get("patient_name") or existing.get("reference") or "Scheduled Patient",
                    "appointment_id": slot_id,
                    "acuity": "normal",
                },
            )

    log_audit(_db(), user, f"appointment_{action}", "appointment_slot", slot_id)
    return {k: v for k, v in updated.items() if k not in {"_id", "patient_id", "consultation_note"}}


def create_walkin_queue_entry(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    department = data.get("department", "General").strip() or "General"
    acuity = data.get("acuity", "normal").strip().lower()
    if acuity not in {"emergency", "urgent", "normal"}:
        acuity = "normal"

    # Avoid duplicate queue entry for the same checked-in appointment
    appt_id = data.get("appointment_id")
    if appt_id:
        existing_q = _db().queue_entries.find_one({"appointment_id": appt_id, "status": {"$in": ["waiting", "called", "in_consultation"]}})
        if existing_q:
            existing_q.pop("_id", None)
            return existing_q

    prefix = re.sub(r"[^A-Z]", "", department.upper())[:4] or "OPD"
    seq = _next_sequence(f"queue:{hid}:{prefix}")
    token = f"{prefix}-{seq:03d}"
    waiting_ahead = _db().queue_entries.count_documents({"hospital_id": hid, "department": department, "status": "waiting"})
    est_wait = _estimate_wait_minutes(waiting_ahead, stage="Consultation", patient_type="Emergency" if acuity == "emergency" else "Walk-in")
    priority_rank = 0 if acuity == "emergency" else (1 if acuity == "urgent" else 2)

    qid = uuid.uuid4().hex
    entry = {
        "_id": qid,
        "id": qid,
        "token": token,
        "hospital_id": hid,
        "department": department,
        "doctor_id": data.get("doctor_id") or "",
        "doctor_name": data.get("doctor_name") or "Next Available Physician",
        "appointment_id": appt_id or "",
        "patient_name": data.get("patient_name", "Walk-in Patient").strip(),
        "acuity": acuity,
        "priority_rank": priority_rank,
        "queue_ahead": waiting_ahead,
        "estimated_wait_min": est_wait,
        "status": "waiting",
        "source": "appointment" if appt_id else "walk_in",
        "created_at": _now(),
        "updated_at": _now(),
    }
    _db().queue_entries.insert_one(entry)
    log_audit(_db(), user, "queue_add", "queue_entry", token, details=f"dept={department} acuity={acuity}")
    entry.pop("_id", None)
    return entry


def get_live_queue(user: dict, *, hospital_id: str | None = None, department: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {}
    if hid:
        q["hospital_id"] = hid
    if department and department != "all":
        q["department"] = department

    entries = clean(
        _db().queue_entries.find(q, {"_id": 0})
        .sort([("priority_rank", 1), ("created_at", 1)])
        .limit(200)
    )
    active_entries = [e for e in entries if e.get("status") in {"waiting", "called", "in_consultation"}]
    completed_today = sum(1 for e in entries if e.get("status") == "completed")
    waiting = [e for e in active_entries if e.get("status") == "waiting"]
    avg_wait = round(sum(e.get("estimated_wait_min", 10) for e in waiting) / len(waiting), 1) if waiting else 0.0
    return {
        "hospital_id": hid,
        "waiting_count": len(waiting),
        "emergency_waiting": sum(1 for e in waiting if e.get("acuity") == "emergency"),
        "in_consultation_count": sum(1 for e in active_entries if e.get("status") in {"called", "in_consultation"}),
        "completed_count": completed_today,
        "avg_estimated_wait_min": avg_wait,
        "entries": entries,
    }


def perform_queue_action(user: dict, action: str, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=False)
    token_or_id = data.get("id") or data.get("token")

    if action == "call-next":
        q: dict[str, Any] = {"status": "waiting"}
        if hid:
            q["hospital_id"] = hid
        if data.get("department") and data["department"] != "all":
            q["department"] = data["department"]
        next_entry = _db().queue_entries.find_one(q, sort=[("priority_rank", 1), ("created_at", 1)])
        if not next_entry:
            raise HTTPException(404, "No waiting patients in the selected queue")
        updated = _db().queue_entries.find_one_and_update(
            {"_id": next_entry["_id"], "status": "waiting"},
            {"$set": {"status": "called", "called_at": _now(), "updated_at": _now()}},
            return_document=ReturnDocument.AFTER,
        )
        log_audit(_db(), user, "queue_call_next", "queue_entry", updated["token"])
        updated.pop("_id", None)
        return updated

    if not token_or_id:
        raise HTTPException(422, "Queue entry id or token required")
    existing = _db().queue_entries.find_one({"$or": [{"_id": token_or_id}, {"token": token_or_id}]})
    if not existing:
        raise HTTPException(404, "Queue entry not found")
    resolve_hospital_scope(user, existing["hospital_id"])

    updates: dict[str, Any] = {"updated_at": _now()}
    if action == "start":
        updates["status"] = "in_consultation"
        updates["started_at"] = _now()
    elif action == "complete":
        updates["status"] = "completed"
        updates["completed_at"] = _now()
    elif action == "skip":
        updates["status"] = "skipped"
        updates["skipped_at"] = _now()
    elif action == "cancel":
        updates["status"] = "cancelled"
    elif action == "priority":
        acuity = (data.get("acuity") or "emergency").lower()
        if acuity not in {"emergency", "urgent", "normal"}:
            raise HTTPException(422, "Invalid acuity")
        updates["acuity"] = acuity
        updates["priority_rank"] = 0 if acuity == "emergency" else (1 if acuity == "urgent" else 2)
    elif action == "reassign":
        updates["doctor_id"] = data.get("doctor_id", "")
        updates["doctor_name"] = data.get("doctor_name", existing.get("doctor_name", ""))
        if data.get("department"):
            updates["department"] = data["department"]
    else:
        raise HTTPException(422, f"Unsupported queue action '{action}'")

    updated = _db().queue_entries.find_one_and_update({"_id": existing["_id"]}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, f"queue_{action}", "queue_entry", existing["token"])
    updated.pop("_id", None)
    return updated


# ---------------------------------------------------------------------------
# 7. Hospital Operations: Wards, Beds, Rooms, Equipment
# ---------------------------------------------------------------------------

def list_wards(user: dict, hospital_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q = {"hospital_id": hid} if hid else {}
    wards = clean(_db().wards.find(q, {"_id": 0}).sort("name", 1).limit(200))
    for w in wards:
        w["beds_total"] = _db().beds.count_documents({"ward_id": w["id"]})
        w["beds_occupied"] = _db().beds.count_documents({"ward_id": w["id"], "status": "occupied"})
        w["beds_available"] = _db().beds.count_documents({"ward_id": w["id"], "status": "available"})
    return wards


def create_ward(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    wid = uuid.uuid4().hex
    ward = {
        "_id": wid,
        "id": wid,
        "hospital_id": hid,
        "name": data["name"].strip(),
        "ward_type": data.get("ward_type", "general").strip().lower(),
        "floor": data.get("floor", "1").strip(),
        "capacity": int(data.get("capacity", 10)),
        "status": "active",
        "created_at": _now(),
    }
    _db().wards.insert_one(ward)

    # Optionally auto-create initial numbered beds up to requested count
    auto_beds = min(40, int(data.get("initial_beds", 0)))
    prefix = re.sub(r"[^A-Z0-9]", "", ward["name"].upper())[:3] or "BED"
    for i in range(1, auto_beds + 1):
        bid = uuid.uuid4().hex
        _db().beds.insert_one({
            "_id": bid,
            "id": bid,
            "hospital_id": hid,
            "ward_id": wid,
            "ward_name": ward["name"],
            "bed_number": f"{prefix}-{i:02d}",
            "bed_type": ward["ward_type"],
            "status": "available",
            "created_at": _now(),
        })
    log_audit(_db(), user, "create_ward", "ward", wid, details=ward["name"])
    ward.pop("_id", None)
    return ward


def list_beds(user: dict, hospital_id: str | None = None, ward_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {}
    if hid:
        q["hospital_id"] = hid
    if ward_id and ward_id != "all":
        q["ward_id"] = ward_id
    return clean(_db().beds.find(q, {"_id": 0}).sort("bed_number", 1).limit(500))


def create_bed(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    ward = _db().wards.find_one({"_id": data["ward_id"], "hospital_id": hid})
    if not ward:
        raise HTTPException(404, "Ward not found in this hospital")
    bid = uuid.uuid4().hex
    bed = {
        "_id": bid,
        "id": bid,
        "hospital_id": hid,
        "ward_id": ward["id"],
        "ward_name": ward["name"],
        "bed_number": data["bed_number"].strip(),
        "bed_type": data.get("bed_type", ward.get("ward_type", "general")),
        "status": "available",
        "created_at": _now(),
    }
    _db().beds.insert_one(bed)
    log_audit(_db(), user, "create_bed", "bed", bid, details=bed["bed_number"])
    bed.pop("_id", None)
    return bed


def update_bed_status(user: dict, bed_id: str, status: str, occupant_ref: str = "") -> dict:
    existing = _db().beds.find_one({"_id": bed_id})
    if not existing:
        raise HTTPException(404, "Bed not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    if status not in {"available", "occupied", "maintenance", "cleaning"}:
        raise HTTPException(422, "Invalid bed status")
    updated = _db().beds.find_one_and_update(
        {"_id": bed_id},
        {"$set": {"status": status, "occupant_ref": occupant_ref.strip() if status == "occupied" else "", "updated_at": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    log_audit(_db(), user, "update_bed_status", "bed", bed_id, details=status)
    updated.pop("_id", None)
    return updated


def list_rooms(user: dict, hospital_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q = {"hospital_id": hid} if hid else {}
    return clean(_db().rooms.find(q, {"_id": 0}).sort("room_number", 1).limit(300))


def create_room(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    rid = uuid.uuid4().hex
    room = {
        "_id": rid,
        "id": rid,
        "hospital_id": hid,
        "room_number": data["room_number"].strip(),
        "room_type": data.get("room_type", "consultation").strip().lower(),
        "department": data.get("department", "General").strip(),
        "floor": data.get("floor", "1").strip(),
        "status": "available",
        "created_at": _now(),
    }
    _db().rooms.insert_one(room)
    log_audit(_db(), user, "create_room", "room", rid, details=room["room_number"])
    room.pop("_id", None)
    return room


def update_room(user: dict, room_id: str, data: dict[str, Any]) -> dict:
    existing = _db().rooms.find_one({"_id": room_id})
    if not existing:
        raise HTTPException(404, "Room not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    updates = {k: v for k, v in data.items() if k in {"room_number", "room_type", "department", "floor", "status"} and v is not None}
    updates["updated_at"] = _now()
    updated = _db().rooms.find_one_and_update({"_id": room_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "update_room", "room", room_id)
    updated.pop("_id", None)
    return updated


def delete_room(user: dict, room_id: str) -> dict:
    existing = _db().rooms.find_one({"_id": room_id})
    if not existing:
        raise HTTPException(404, "Room not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().rooms.delete_one({"_id": room_id})
    log_audit(_db(), user, "delete_room", "room", room_id)
    return {"id": room_id, "deleted": True}


def delete_ward(user: dict, ward_id: str) -> dict:
    existing = _db().wards.find_one({"_id": ward_id})
    if not existing:
        raise HTTPException(404, "Ward not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().beds.delete_many({"ward_id": ward_id})
    _db().wards.delete_one({"_id": ward_id})
    log_audit(_db(), user, "delete_ward", "ward", ward_id)
    return {"id": ward_id, "deleted": True}


def delete_bed(user: dict, bed_id: str) -> dict:
    existing = _db().beds.find_one({"_id": bed_id})
    if not existing:
        raise HTTPException(404, "Bed not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().beds.delete_one({"_id": bed_id})
    log_audit(_db(), user, "delete_bed", "bed", bed_id)
    return {"id": bed_id, "deleted": True}


def list_equipment(user: dict, hospital_id: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q = {"hospital_id": hid} if hid else {}
    return clean(_db().equipment.find(q, {"_id": 0}).sort("name", 1).limit(300))


def create_equipment(user: dict, data: dict[str, Any]) -> dict:
    hid = resolve_hospital_scope(user, data.get("hospital_id"), required_for_super=True)
    assert hid is not None
    eid = uuid.uuid4().hex
    eq = {
        "_id": eid,
        "id": eid,
        "hospital_id": hid,
        "name": data["name"].strip(),
        "category": data.get("category", "Diagnostics").strip(),
        "serial_number": data.get("serial_number", "").strip(),
        "department": data.get("department", "General").strip(),
        "status": data.get("status", "operational").strip().lower(),
        "last_maintenance": data.get("last_maintenance", _now()[:10]),
        "created_at": _now(),
    }
    _db().equipment.insert_one(eq)
    log_audit(_db(), user, "create_equipment", "equipment", eid, details=eq["name"])
    eq.pop("_id", None)
    return eq


def update_equipment_status(user: dict, equipment_id: str, status: str) -> dict:
    existing = _db().equipment.find_one({"_id": equipment_id})
    if not existing:
        raise HTTPException(404, "Equipment not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    if status not in {"operational", "in_use", "maintenance", "offline"}:
        raise HTTPException(422, "Invalid equipment status")
    updated = _db().equipment.find_one_and_update(
        {"_id": equipment_id},
        {"$set": {"status": status, "updated_at": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    log_audit(_db(), user, "update_equipment", "equipment", equipment_id, details=status)
    updated.pop("_id", None)
    return updated


def update_equipment(user: dict, equipment_id: str, data: dict[str, Any]) -> dict:
    existing = _db().equipment.find_one({"_id": equipment_id})
    if not existing:
        raise HTTPException(404, "Equipment not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    updates = {k: v for k, v in data.items() if k in {"name", "category", "serial_number", "department", "status", "last_maintenance"} and v is not None}
    updates["updated_at"] = _now()
    updated = _db().equipment.find_one_and_update({"_id": equipment_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "update_equipment", "equipment", equipment_id)
    updated.pop("_id", None)
    return updated


def delete_equipment(user: dict, equipment_id: str) -> dict:
    existing = _db().equipment.find_one({"_id": equipment_id})
    if not existing:
        raise HTTPException(404, "Equipment not found")
    resolve_hospital_scope(user, existing["hospital_id"])
    _db().equipment.delete_one({"_id": equipment_id})
    log_audit(_db(), user, "delete_equipment", "equipment", equipment_id)
    return {"id": equipment_id, "deleted": True}


# ---------------------------------------------------------------------------
# 8. Analytics, CSV Exports, Audit Logs & Settings
# ---------------------------------------------------------------------------

def get_dashboard_analytics(user: dict, hospital_id: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    scope = {"hospital_id": hid} if hid else {}
    appt_scope = {**scope, "status": {"$ne": "available"}}

    today = datetime.now(timezone.utc).date()
    days = [(today - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]
    trend = [
        {
            "date": day,
            "appointments": _db().appointment_slots.count_documents({
                **appt_scope,
                "scheduled_at": {"$gte": day, "$lt": (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()},
            }),
            "queue_tokens": _db().queue_entries.count_documents({
                **scope,
                "created_at": {"$gte": day, "$lt": (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()},
            }),
        }
        for day in days
    ]

    status_counts = {
        s: _db().appointment_slots.count_documents({**scope, "status": s})
        for s in ("booked", "checked_in", "in_consultation", "completed", "cancelled", "no_show")
    }

    # Department breakdown
    dept_counts: dict[str, int] = {}
    for row in _db().appointment_slots.find(appt_scope, {"department": 1}).limit(1000):
        d = row.get("department") or "General"
        dept_counts[d] = dept_counts.get(d, 0) + 1
    for row in _db().queue_entries.find(scope, {"department": 1}).limit(1000):
        d = row.get("department") or "General"
        dept_counts[d] = dept_counts.get(d, 0) + 1
    department_load = [{"department": k, "volume": v} for k, v in sorted(dept_counts.items(), key=lambda x: -x[1])[:8]]

    total_beds = _db().beds.count_documents(scope)
    occupied_beds = _db().beds.count_documents({**scope, "status": "occupied"})
    waiting_q = _db().queue_entries.count_documents({**scope, "status": "waiting"})
    doctors_count = _db().doctors.count_documents({**scope, "status": "active"}) or _db().users.count_documents({**scope, "role": "doctor", "disabled": {"$ne": True}})

    return {
        "scope_hospital_id": None if hid == "__unassigned__" else hid,
        "kpis": {
            "hospitals_active": _db().hospitals.count_documents({"active": True}) if not hid else (0 if hid == "__unassigned__" else 1),
            "hospitals_pending": 0 if hid else (_db().hospitals.count_documents({"status": "pending"}) + _db().hospital_applications.count_documents({"status": "submitted"})),
            "doctors_active": doctors_count,
            "staff_active": _db().staff_directory.count_documents({**scope, "status": "active"}),
            "appointments_total": sum(status_counts.values()),
            "queue_waiting": waiting_q,
            "emergency_waiting": _db().queue_entries.count_documents({**scope, "status": "waiting", "acuity": "emergency"}),
            "estimated_avg_wait_min": _estimate_wait_minutes(waiting_q),
            "bed_total": total_beds,
            "bed_occupied": occupied_beds,
            "bed_occupancy_pct": round((occupied_beds / total_beds) * 100, 1) if total_beds else 0.0,
            "patients_registered": _db().operational_patients.count_documents(scope),
        },
        "trend": trend,
        "appointment_statuses": status_counts,
        "department_load": department_load,
        "simpy_preview": simulate_queue(max(4, waiting_q + 4), max(1, doctors_count or 2), 12, 0.18),
        "optimization_preview": optimize_staffing(max(6, waiting_q + 6), 12, 0.18, 10.0, 25.0),
    }


def export_csv_report(user: dict, kind: str, hospital_id: str | None = None) -> str:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    buf = io.StringIO()
    writer = csv.writer(buf)

    if kind == "appointments":
        rows = list_appointments(user, hospital_id=hid)
        writer.writerow(["reference", "department", "doctor_name", "scheduled_at", "status"])
        for r in rows:
            writer.writerow([r.get("reference", ""), r.get("department", ""), r.get("doctor_name", ""), r.get("scheduled_at", ""), r.get("status", "")])
    elif kind == "queue":
        rows = get_live_queue(user, hospital_id=hid)["entries"]
        writer.writerow(["token", "department", "acuity", "status", "estimated_wait_min", "created_at"])
        for r in rows:
            writer.writerow([r.get("token", ""), r.get("department", ""), r.get("acuity", ""), r.get("status", ""), r.get("estimated_wait_min", ""), r.get("created_at", "")])
    elif kind == "doctors":
        rows = list_doctors(user, hospital_id=hid)
        writer.writerow(["full_name", "email", "specialization", "department_name", "verification_status", "status"])
        for r in rows:
            writer.writerow([r.get("full_name", ""), r.get("email", ""), r.get("specialization", ""), r.get("department_name", ""), r.get("verification_status", ""), r.get("status", "")])
    elif kind == "audits":
        q = {"target_id": hid} if hid else {}
        rows = clean(_db().audit_logs.find(q, {"_id": 0}).sort("timestamp", -1).limit(300))
        writer.writerow(["timestamp", "actor_email", "actor_role", "action", "target_type", "target_id", "status", "details"])
        for r in rows:
            writer.writerow([r.get("timestamp", ""), r.get("actor_email", ""), r.get("actor_role", ""), r.get("action", ""), r.get("target_type", ""), r.get("target_id", ""), r.get("status", ""), r.get("details", "")])
    else:
        raise HTTPException(422, "Unsupported CSV export report type")

    log_audit(_db(), user, "export_csv", "report", kind, details=f"hospital={hid or 'all'}")
    return buf.getvalue()


def list_admin_audit_logs(user: dict, hospital_id: str | None = None, action_filter: str | None = None) -> list[dict]:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    q: dict[str, Any] = {}
    if hid:
        q["$or"] = [{"target_id": hid}, {"details": {"$regex": re.escape(hid), "$options": "i"}}, {"actor_uid": user["sub"]}]
    if action_filter:
        q["action"] = {"$regex": re.escape(action_filter.strip()), "$options": "i"}
    return clean(_db().audit_logs.find(q, {"_id": 0}).sort("timestamp", -1).limit(200))


def get_admin_settings(user: dict, hospital_id: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    key = hid or "__platform__"
    doc = _db().admin_settings.find_one({"_id": key}, {"_id": 0}) or {
        "id": key,
        "hospital_id": hid,
        "timezone": "Asia/Kolkata",
        "slot_duration_min": 15,
        "allow_walkins": True,
        "auto_queue_notifications": True,
        "emergency_fast_track": True,
        "maintenance_mode": False,
        "clinical_disclaimer": "HealthVerse AI is a clinical decision support platform and does not autonomously diagnose or prescribe.",
    }
    return doc


def update_admin_settings(user: dict, data: dict[str, Any], hospital_id: str | None = None) -> dict:
    hid = resolve_hospital_scope(user, hospital_id)
    key = hid or "__platform__"
    if key == "__platform__" and user.get("role") != "super_admin":
        raise HTTPException(403, "Only Super Admin can update platform settings")
    allowed = {"timezone", "slot_duration_min", "allow_walkins", "auto_queue_notifications", "emergency_fast_track", "maintenance_mode", "clinical_disclaimer", "operating_hours"}
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    updates["id"] = key
    updates["hospital_id"] = hid
    updates["updated_at"] = _now()
    updates["updated_by"] = user["sub"]
    updated = _db().admin_settings.find_one_and_update({"_id": key}, {"$set": updates}, upsert=True, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "update_settings", "settings", key)
    updated.pop("_id", None)
    return updated
