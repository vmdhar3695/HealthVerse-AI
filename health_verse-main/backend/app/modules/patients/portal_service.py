"""Unified Patient Portal service sharing MongoDB collections with Admin & Doctor portals."""

from __future__ import annotations

import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from fpdf import FPDF
from pymongo import ReturnDocument

from backend.app.core import database as database_mod
from backend.app.core.config import DEMO_MODE
from backend.app.core.security import log_audit
from backend.app.modules.consent.service import grant_consent, list_consents, revoke_consent
from backend.app.modules.healthtwin.service import (
    compute_patient_state,
    forecast_patient_vitals,
    get_or_update_twin,
    get_twin_history,
    score_twin_risks,
)
from backend.app.modules.maps import service as maps_svc
from backend.app.modules.notifications.service import send_email_notification
from backend.app.repositories.mongo_repo import clean
from backend.app.schemas.common import ConsentInput
from ml.healthtwin.causal_simulation import estimate_lifestyle_causal_adjustment
from ml.rag.document_parser import extract_pdf_pages, extract_structured_labs
from ml.rag.generation import grounded_qa, summarize_document


RECORD_CATEGORIES: list[str] = [
    "Blood Reports",
    "CBC Reports",
    "Diabetes Reports",
    "Thyroid Reports",
    "Lipid Profiles",
    "Urine Reports",
    "X-ray Reports",
    "MRI Reports",
    "CT Scan Reports",
    "Prescriptions",
    "Consultation Documents",
    "Doctor-Uploaded Documents",
    "Other Medical Records",
]

MEASUREMENT_META: dict[str, tuple[str, str, float, float]] = {
    "8480-6": ("Systolic Blood Pressure", "mmHg", 40, 300),
    "8462-4": ("Diastolic Blood Pressure", "mmHg", 20, 200),
    "8867-4": ("Heart Rate", "bpm", 20, 300),
    "2339-0": ("Blood Glucose", "mg/dL", 10, 1000),
    "4548-4": ("HbA1c", "%", 1, 30),
    "29463-7": ("Weight", "kg", 1, 500),
    "8302-2": ("Height", "cm", 30, 260),
    "39156-5": ("BMI", "kg/m2", 8, 100),
    "8310-5": ("Temperature", "degC", 30, 45),
    "2708-6": ("Oxygen Saturation", "%", 1, 100),
    "2093-3": ("Total Cholesterol", "mg/dL", 40, 700),
}

ALLOWED_IMAGE_SIGNATURES: dict[str, tuple[bytes, str]] = {
    ".png": (b"\x89PNG\r\n\x1a\n", "image/png"),
    ".jpg": (b"\xff\xd8\xff", "image/jpeg"),
    ".jpeg": (b"\xff\xd8\xff", "image/jpeg"),
}


def _db():
    return database_mod.db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def _patient_scope(user: dict) -> tuple[str, dict]:
    if user.get("role") != "patient" or not user.get("patient_id"):
        raise HTTPException(403, "Patient workspace access required")
    pid = str(user["patient_id"])
    patient = _db().patients.find_one({"_id": pid})
    if not patient:
        u = _db().users.find_one({"_id": user["sub"]}) or {}
        patient = {
            "_id": pid,
            "Id": pid,
            "SOURCE": "healthverse_account",
            "FIRST": (u.get("full_name") or user.get("email", "").split("@")[0]),
            "EMAIL": user.get("email", ""),
            "created_at": _now(),
        }
        _db().patients.insert_one(patient)
    return pid, patient


def _patient_summary_fields(user: dict, patient: dict) -> dict[str, Any]:
    u = _db().users.find_one({"_id": user["sub"]}, {"_id": 0}) or {}
    op = _db().operational_patients.find_one({"$or": [{"user_id": user["sub"]}, {"email": user.get("email", "").lower()}]}, {"_id": 0}) or {}
    full_name = (
        u.get("full_name")
        or " ".join(p for p in [patient.get("FIRST", ""), patient.get("LAST", "")] if p).strip()
        or op.get("full_name")
        or user.get("email", "Patient").split("@")[0]
    )
    return {
        "patient_id": patient.get("Id") or patient["_id"],
        "patient_code": op.get("patient_code") or f"HV-{str(user['sub'])[:8].upper()}",
        "user_id": user["sub"],
        "full_name": full_name,
        "email": user.get("email", ""),
        "phone": u.get("phone") or patient.get("PHONE") or op.get("phone") or "",
        "date_of_birth": patient.get("BIRTHDATE") or u.get("date_of_birth") or "",
        "gender": patient.get("GENDER") or u.get("gender") or op.get("gender") or "",
        "address": patient.get("ADDRESS") or u.get("address") or op.get("address") or "",
        "blood_group": patient.get("blood_group") or op.get("blood_group") or "",
        "photo_url": u.get("photo_url") or patient.get("photo_url") or "",
        "emergency_contact": patient.get("emergency_contact") or {
            "name": op.get("emergency_contact_name", ""),
            "relationship": "",
            "phone": op.get("emergency_contact_phone", ""),
        },
        "notification_preferences": patient.get("notification_preferences") or {
            "appointments": True,
            "reports": True,
            "prescriptions": True,
            "healthtwin": True,
        },
    }


def _create_patient_notification(
    pid: str,
    email: str | None,
    category: str,
    title: str,
    message: str,
    *,
    link_tab: str = "",
    hospital_id: str | None = None,
) -> None:
    nid = uuid.uuid4().hex
    _db().notifications.insert_one({
        "_id": nid,
        "id": nid,
        "patient_id": pid,
        "recipient_email": (email or "").strip().lower(),
        "recipient_role": "patient",
        "hospital_id": hospital_id,
        "category": category,
        "type": category,
        "title": title,
        "message": message,
        "link_tab": link_tab,
        "read": False,
        "created_at": _now(),
    })


# ---------------------------------------------------------------------------
# 1. Shared Medical Document Ingestion (Patient & Doctor)
# ---------------------------------------------------------------------------

def ingest_shared_medical_document(
    *,
    pid: str,
    filename: str,
    raw_bytes: bytes,
    category: str,
    uploaded_by_role: str,
    uploaded_by_uid: str,
    uploaded_by_name: str,
    report_date: str = "",
    hospital_name: str = "",
    description: str = "",
    hospital_id: str | None = None,
) -> dict[str, Any]:
    if not raw_bytes:
        raise HTTPException(400, "Uploaded file is empty")
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(413, "File exceeds 10 MB limit")

    lower_name = (filename or "document.pdf").strip().lower()
    ext = "." + lower_name.rsplit(".", 1)[-1] if "." in lower_name else ""

    pages: list[str] = []
    extracted_labs: list[dict[str, Any]] = []
    ai_status = "UPLOADED"
    content_type = "application/pdf"

    if raw_bytes.startswith(b"%PDF-"):
        content_type = "application/pdf"
        try:
            pages = extract_pdf_pages(raw_bytes)
            if any(p.strip() for p in pages):
                if sum(len(p.encode("utf-8")) for p in pages) > 1_000_000:
                    raise HTTPException(413, "Extracted PDF text exceeds 1 MB limit")
                extracted_labs = extract_structured_labs(pages)[:1000]
                ai_status = "AI_ANALYSED"
            else:
                ai_status = "PROCESSING_FAILED"
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(400, "Invalid or corrupted PDF file") from exc
    elif ext in ALLOWED_IMAGE_SIGNATURES:
        sig, mime = ALLOWED_IMAGE_SIGNATURES[ext]
        if not raw_bytes.startswith(sig):
            raise HTTPException(400, f"File bytes do not match {ext} image format")
        content_type = mime
        ai_status = "UPLOADED"
    else:
        raise HTTPException(400, "Supported formats are PDF, JPG, JPEG, and PNG")

    clean_cat = category.strip() if category and category.strip() in RECORD_CATEGORIES else (
        "Doctor-Uploaded Documents" if uploaded_by_role == "doctor" else "Other Medical Records"
    )
    doc_id = uuid.uuid4().hex
    now_iso = _now()
    doctor_review_status = "REVIEWED" if uploaded_by_role == "doctor" else "PENDING_DOCTOR_REVIEW"
    labs_verified = uploaded_by_role == "doctor"
    for item in extracted_labs:
        item["verified"] = labs_verified
        item["source"] = f"uploaded_by_{uploaded_by_role}"

    record = {
        "id": doc_id,
        "patient": pid,
        "name": filename or f"record_{doc_id[:8]}.pdf",
        "category": clean_cat,
        "report_date": (report_date or now_iso[:10]).strip(),
        "hospital_name": hospital_name.strip(),
        "hospital_id": hospital_id,
        "description": description.strip(),
        "content_type": content_type,
        "pages": pages,
        "original_pdf": raw_bytes,
        "extracted_labs": extracted_labs,
        "labs_verified": labs_verified,
        "ai_status": ai_status,
        "doctor_review_status": doctor_review_status,
        "review_status": "reviewed" if labs_verified else "pending_review",
        "uploaded_by_role": uploaded_by_role,
        "uploaded_by_uid": uploaded_by_uid,
        "uploaded_by_name": uploaded_by_name,
        "uploaded_at": now_iso,
        "comments": [],
    }
    _db().documents.insert_one(record)

    if uploaded_by_role == "doctor":
        p_doc = _db().patients.find_one({"_id": pid}, {"EMAIL": 1}) or {}
        _create_patient_notification(
            pid,
            p_doc.get("EMAIL"),
            "report",
            "New Medical Report Uploaded by Doctor",
            f"{uploaded_by_name} uploaded '{record['name']}' ({clean_cat}).",
            link_tab="records",
            hospital_id=hospital_id,
        )

    # Refresh HealthTwin snapshot in background-safe manner if patient exists
    try:
        get_or_update_twin(pid)
    except Exception:
        pass

    return {k: v for k, v in record.items() if k not in {"_id", "original_pdf", "pages"}}


# ---------------------------------------------------------------------------
# 2. Dashboard & Overview
# ---------------------------------------------------------------------------

def get_patient_dashboard(user: dict) -> dict[str, Any]:
    pid, patient = _patient_scope(user)
    profile = _patient_summary_fields(user, patient)

    docs = clean(_db().documents.find({"patient": pid}, {"_id": 0, "original_pdf": 0, "pages": 0}).sort("uploaded_at", -1).limit(50))
    appts = clean(_db().appointment_slots.find({"patient_id": pid}, {"_id": 0}).sort("scheduled_at", 1).limit(50))
    now_iso = _now()
    upcoming_appts = [a for a in appts if a.get("status") in {"booked", "pending", "confirmed", "checked_in", "reschedule_requested"} and str(a.get("scheduled_at", "")) >= now_iso[:10]]
    active_rx = clean(_db().prescriptions.find({"patient_id": pid, "status": "ACTIVE"}, {"_id": 0}).sort("created_at", -1).limit(20))
    consultations = clean(_db().consultations.find({"patient_id": pid, "status": "finalised"}, {"_id": 0}).sort("created_at", -1).limit(20))
    follow_ups = clean(_db().follow_ups.find({"patient_id": pid, "status": {"$in": ["pending", "scheduled"]}}, {"_id": 0}).sort("recommended_date", 1).limit(20))
    unread_notif = _db().notifications.count_documents({"$or": [{"patient_id": pid}, {"recipient_email": profile["email"], "recipient_role": "patient"}], "read": False})

    latest_twin = _db().twin_states.find_one({"patient": pid}, {"_id": 0}, sort=[("created_at", -1)])
    completeness = get_healthtwin_completeness(user)

    # Latest recorded measurements (each paired with its recorded date!)
    latest_obs: list[dict[str, Any]] = []
    for code, (label, unit, _, _) in list(MEASUREMENT_META.items())[:6]:
        row = _db().observations.find_one({"PATIENT": pid, "CODE": code}, {"_id": 0}, sort=[("DATE", -1)])
        if row:
            latest_obs.append({
                "code": code,
                "label": label,
                "value": row.get("VALUE"),
                "unit": row.get("UNITS") or unit,
                "date": str(row.get("DATE", ""))[:10],
                "source": row.get("source") or "record",
            })

    conditions = clean(_db().conditions.find({"PATIENT": pid}, {"_id": 0, "DESCRIPTION": 1, "START": 1, "source": 1}).sort("START", -1).limit(10))
    allergies = (patient.get("medical_history") or {}).get("allergies", [])

    # Grounded AI insights (each strictly backed by real DB source & date)
    insights: list[dict[str, str]] = []
    if docs:
        d0 = docs[0]
        insights.append({
            "title": f"Report available: {d0.get('name')}",
            "detail": f"Uploaded by {d0.get('uploaded_by_role', 'patient').title()} ({d0.get('category', 'Medical Record')}). Status: {d0.get('doctor_review_status', 'PENDING_DOCTOR_REVIEW')}.",
            "source": d0.get("name", "Medical Record"),
            "date": str(d0.get("uploaded_at", ""))[:10],
        })
    if consultations:
        c0 = consultations[0]
        insights.append({
            "title": f"Latest consultation summary with {c0.get('doctor_name', 'Physician')}",
            "detail": c0.get("diagnosis") or c0.get("treatment_plan") or "Consultation summary released to your portal.",
            "source": f"Consultation ({c0.get('doctor_name', 'Doctor')})",
            "date": str(c0.get("finalised_at") or c0.get("created_at", ""))[:10],
        })
    if follow_ups:
        f0 = follow_ups[0]
        insights.append({
            "title": "Recommended follow-up upcoming",
            "detail": f"Follow-up with {f0.get('doctor_name', 'Doctor')} recommended on {f0.get('recommended_date', '')[:10]}.",
            "source": "Doctor Follow-up Plan",
            "date": str(f0.get("created_at", ""))[:10],
        })
    if len(latest_obs) >= 1:
        m0 = latest_obs[0]
        insights.append({
            "title": f"Latest {m0['label']}: {m0['value']} {m0['unit']}",
            "detail": f"Recorded on {m0['date']} ({m0['source'].replace('_', ' ')}).",
            "source": f"Health Tracking ({m0['label']})",
            "date": m0["date"],
        })

    return {
        "profile": profile,
        "stats": {
            "total_reports": len(docs),
            "upcoming_appointments": len(upcoming_appts),
            "active_prescriptions": len(active_rx),
            "consultations_count": len(consultations),
            "healthtwin_ready": completeness["available_count"] >= 3,
            "healthtwin_completeness_pct": completeness["completeness_pct"],
            "follow_ups_count": len(follow_ups),
            "unread_notifications": unread_notif,
        },
        "upcoming_appointment": upcoming_appts[0] if upcoming_appts else None,
        "recent_reports": docs[:5],
        "health_overview": {
            "latest_measurements": latest_obs,
            "conditions": conditions,
            "allergies": allergies,
            "active_medications": [m for rx in active_rx for m in (rx.get("medicines") or [])][:6],
            "twin_last_updated": (latest_twin or {}).get("as_of"),
        },
        "ai_insights": insights,
    }


# ---------------------------------------------------------------------------
# 3. Hospitals, Doctors & Availability (Connected to Admin & Doctor Data)
# ---------------------------------------------------------------------------

def search_patient_hospitals(
    *,
    search: str = "",
    city: str = "",
    specialization: str = "",
    lat: float | None = None,
    lon: float | None = None,
    radius_km: float = 100.0,
) -> list[dict[str, Any]]:
    q: dict[str, Any] = {"active": True, "status": {"$ne": "archived"}}
    if city.strip():
        q["city"] = {"$regex": city.strip(), "$options": "i"}
    if search.strip():
        rx = {"$regex": search.strip(), "$options": "i"}
        q["$or"] = [{"name": rx}, {"city": rx}, {"address": rx}, {"departments": rx}, {"facilities": rx}]

    rows = clean(_db().hospitals.find(q, {"_id": 0}).limit(200))
    out: list[dict[str, Any]] = []
    for h in rows:
        hid = h["id"]
        docs = clean(_db().doctors.find(
            {"$or": [{"hospital_id": hid}, {"hospital_ids": hid}], "status": {"$ne": "archived"}},
            {"_id": 0, "id": 1, "full_name": 1, "specialization": 1, "department_name": 1, "verification_status": 1, "consultation_fee": 1},
        ).limit(50))
        if specialization.strip():
            sp = specialization.strip().lower()
            has_dept = any(sp in str(d).lower() for d in (h.get("departments") or []))
            has_doc = any(sp in str(d.get("specialization", "")).lower() or sp in str(d.get("department_name", "")).lower() for d in docs)
            if not (has_dept or has_doc):
                continue
        loc = h.get("location") or {}
        coords = loc.get("coordinates") if isinstance(loc, dict) else None
        h_lon = h.get("longitude") if h.get("longitude") is not None else (coords[0] if coords else None)
        h_lat = h.get("latitude") if h.get("latitude") is not None else (coords[1] if coords else None)
        dist = _haversine_km(lat, lon, float(h_lat), float(h_lon)) if (lat is not None and lon is not None and h_lat is not None and h_lon is not None) else None
        if dist is not None and dist > radius_km:
            continue
        out.append({
            **h,
            "latitude": h_lat,
            "longitude": h_lon,
            "distance_km": dist,
            "doctors_count": len(docs),
            "doctors": docs,
            "specialisations": h.get("departments") or sorted({d.get("specialization", "") for d in docs if d.get("specialization")}),
        })
    if lat is not None and lon is not None:
        out.sort(key=lambda x: (x["distance_km"] is None, x["distance_km"] or 99999))
    return out


def get_patient_hospital_detail(hospital_id: str) -> dict[str, Any]:
    h = _db().hospitals.find_one({"_id": hospital_id, "active": True}, {"_id": 0})
    if not h:
        raise HTTPException(404, "Hospital not found")
    depts = clean(_db().departments.find({"hospital_id": hospital_id, "status": {"$ne": "archived"}}, {"_id": 0}))
    docs = clean(_db().doctors.find({"$or": [{"hospital_id": hospital_id}, {"hospital_ids": hospital_id}], "status": {"$ne": "archived"}}, {"_id": 0}))
    return {**h, "departments_detail": depts, "doctors": docs}


def search_patient_doctors(
    *,
    search: str = "",
    specialization: str = "",
    hospital_id: str = "",
    city: str = "",
) -> list[dict[str, Any]]:
    q: dict[str, Any] = {"status": {"$ne": "archived"}}
    if hospital_id.strip():
        q["$or"] = [{"hospital_id": hospital_id.strip()}, {"hospital_ids": hospital_id.strip()}]
    if specialization.strip():
        rx_s = {"$regex": specialization.strip(), "$options": "i"}
        q["$and"] = q.get("$and", []) + [{"$or": [{"specialization": rx_s}, {"department_name": rx_s}]}]
    if search.strip():
        rx = {"$regex": search.strip(), "$options": "i"}
        q["$and"] = q.get("$and", []) + [{"$or": [{"full_name": rx}, {"specialization": rx}, {"department_name": rx}]}]

    docs = clean(_db().doctors.find(q, {"_id": 0}).sort("full_name", 1).limit(200))
    hosp_map = {h["id"]: h for h in clean(_db().hospitals.find({"active": True}, {"_id": 0, "id": 1, "name": 1, "city": 1, "address": 1}))}
    out = []
    for d in docs:
        hosp = hosp_map.get(d.get("hospital_id", ""))
        if city.strip() and hosp and city.strip().lower() not in hosp.get("city", "").lower():
            continue
        out.append({
            **d,
            "hospital_name": (hosp or {}).get("name", "Partner Hospital"),
            "hospital_city": (hosp or {}).get("city", ""),
        })
    return out


def get_patient_doctor_detail(doctor_id: str) -> dict[str, Any]:
    doc = _db().doctors.find_one({"_id": doctor_id, "status": {"$ne": "archived"}}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Doctor not found")
    hosp = _db().hospitals.find_one({"_id": doc.get("hospital_id")}, {"_id": 0, "id": 1, "name": 1, "city": 1, "address": 1, "phone": 1})
    schedules = clean(_db().doctor_schedules.find({"doctor_id": doctor_id, "status": "active"}, {"_id": 0}))
    return {**doc, "hospital": hosp, "schedules": schedules}


def get_patient_doctor_availability(doctor_id: str, date_str: str | None = None) -> dict[str, Any]:
    doc = _db().doctors.find_one({"_id": doctor_id, "status": {"$ne": "archived"}}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Doctor not found")
    target_date = (date_str or _today())[:10]
    try:
        dt = datetime.fromisoformat(target_date).replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise HTTPException(422, "Invalid date format, expected YYYY-MM-DD") from exc

    weekday = dt.strftime("%A").lower()
    schedules = list(_db().doctor_schedules.find({"doctor_id": doctor_id, "day_of_week": weekday, "status": "active"}))
    # Generate sensible 30-min default OPD slots if no schedule was created yet so booking always works out of the box
    windows = [(s["start_time"], s["end_time"], int(s.get("slot_duration_min") or 30)) for s in schedules] or [("09:00", "13:00", 30), ("14:00", "17:00", 30)]

    booked_times = {
        str(a.get("scheduled_at", ""))[:16]
        for a in _db().appointment_slots.find(
            {"doctor_id": {"$in": [doctor_id, doc.get("user_id")]}, "status": {"$ne": "cancelled"}, "scheduled_at": {"$regex": f"^{target_date}"}},
            {"scheduled_at": 1},
        )
    }
    blocked = list(_db().doctor_blocked_slots.find({"doctor_id": {"$in": [doctor_id, doc.get("user_id")]}, "date": target_date}))

    slots: list[dict[str, Any]] = []
    for start_t, end_t, dur in windows:
        sh, sm = map(int, start_t.split(":"))
        eh, em = map(int, end_t.split(":"))
        cur = sh * 60 + sm
        end_m = eh * 60 + em
        while cur + dur <= end_m:
            hhmm = f"{cur // 60:02d}:{cur % 60:02d}"
            iso = f"{target_date}T{hhmm}:00+00:00"
            is_blocked = any(b.get("start_time", "00:00") <= hhmm < b.get("end_time", "23:59") for b in blocked)
            is_booked = iso[:16] in booked_times
            if not is_blocked and not is_booked:
                slots.append({"time": hhmm, "scheduled_at": iso, "available": True})
            cur += max(15, dur)

    return {"doctor_id": doctor_id, "doctor_name": doc.get("full_name"), "date": target_date, "slots": slots}


# ---------------------------------------------------------------------------
# 4. Appointments & Queue Status (Shared with Admin & Doctor)
# ---------------------------------------------------------------------------

def book_patient_appointment(user: dict, data: dict[str, Any]) -> dict[str, Any]:
    pid, patient = _patient_scope(user)
    profile = _patient_summary_fields(user, patient)
    hid = data["hospital_id"].strip()
    hospital = _db().hospitals.find_one({"_id": hid, "active": True})
    if not hospital:
        raise HTTPException(404, "Selected hospital not found or inactive")
    doc_id = data["doctor_id"].strip()
    doctor = _db().doctors.find_one({"_id": doc_id, "status": {"$ne": "archived"}})
    if not doctor:
        raise HTTPException(404, "Selected doctor not found")

    scheduled_at = data["scheduled_at"].strip()
    doc_ids = [doc_id] + ([doctor["user_id"]] if doctor.get("user_id") else [])
    if _db().appointment_slots.find_one({
        "doctor_id": {"$in": doc_ids},
        "scheduled_at": scheduled_at,
        "status": {"$nin": ["cancelled", "available"]},
    }):
        raise HTTPException(409, "This time slot was just booked. Please select another slot.")

    appt_id = uuid.uuid4().hex
    ref = f"APT-{appt_id[:6].upper()}"
    doc_entry = {
        "_id": appt_id,
        "id": appt_id,
        "reference": ref,
        "hospital_id": hid,
        "hospital_name": hospital["name"],
        "doctor_id": doc_id,
        "doctor_uid": doctor.get("user_id"),
        "doctor_name": doctor["full_name"],
        "specialization": doctor.get("specialization", "General Medicine"),
        "department": data.get("department") or doctor.get("department_name") or doctor.get("specialization") or "General",
        "patient_id": pid,
        "patient_uid": user["sub"],
        "patient_name": profile["full_name"],
        "patient_email": profile["email"],
        "patient_phone": profile["phone"],
        "scheduled_at": scheduled_at,
        "appointment_type": data.get("appointment_type", "in_person"),
        "reason": data.get("reason", "").strip(),
        "status": "confirmed",
        "created_at": _now(),
        "updated_at": _now(),
    }
    _db().appointment_slots.insert_one(doc_entry)

    # Notify doctor & patient
    if doctor.get("user_id"):
        _db().doctor_notifications.insert_one({
            "_id": uuid.uuid4().hex,
            "doctor_uid": doctor["user_id"],
            "hospital_id": hid,
            "category": "appointment",
            "title": "New Patient Appointment Booked",
            "message": f"{profile['full_name']} booked {doc_entry['department']} on {scheduled_at[:16].replace('T', ' ')}.",
            "read": False,
            "created_at": _now(),
        })
    _create_patient_notification(
        pid,
        profile["email"],
        "appointment",
        "Appointment Confirmed",
        f"Confirmed with {doctor['full_name']} at {hospital['name']} on {scheduled_at[:16].replace('T', ' ')}. Ref: {ref}.",
        link_tab="appointments",
        hospital_id=hid,
    )
    if profile["email"]:
        try:
            send_email_notification(
                profile["email"],
                "appointment_confirmed",
                {
                    "doctor_name": doctor["full_name"],
                    "department": doc_entry["department"],
                    "hospital_name": hospital["name"],
                    "scheduled_at": scheduled_at[:16].replace("T", " "),
                    "reference": ref,
                },
                hospital_id=hid,
                actor_uid=user["sub"],
            )
        except Exception:
            pass

    log_audit(_db(), user, "patient_book_appointment", "appointment", appt_id, details=ref)
    doc_entry.pop("_id", None)
    return doc_entry


def list_patient_appointments(user: dict, *, category: str = "all") -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    rows = clean(_db().appointment_slots.find({"patient_id": pid}, {"_id": 0}).sort("scheduled_at", -1).limit(200))
    if category == "upcoming":
        return [r for r in rows if r.get("status") in {"booked", "pending", "confirmed", "checked_in", "reschedule_requested"}]
    if category in {"pending", "confirmed", "completed", "cancelled", "reschedule_requested"}:
        return [r for r in rows if r.get("status") == category]
    return rows


def get_patient_appointment_detail(user: dict, appt_id: str) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    appt = _db().appointment_slots.find_one({"$or": [{"_id": appt_id}, {"id": appt_id}], "patient_id": pid}, {"_id": 0})
    if not appt:
        raise HTTPException(404, "Appointment not found")
    return appt


def cancel_patient_appointment(user: dict, appt_id: str, reason: str = "") -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    appt = _db().appointment_slots.find_one({"$or": [{"_id": appt_id}, {"id": appt_id}], "patient_id": pid})
    if not appt:
        raise HTTPException(404, "Appointment not found")
    if appt.get("status") in {"completed", "cancelled"}:
        raise HTTPException(409, f"Cannot cancel a {appt.get('status')} appointment")
    updated = _db().appointment_slots.find_one_and_update(
        {"_id": appt["_id"]},
        {"$set": {"status": "cancelled", "cancel_reason": reason.strip(), "updated_at": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    _create_patient_notification(pid, user.get("email"), "appointment", "Appointment Cancelled", f"Appointment {appt.get('reference', appt_id)} was cancelled.", link_tab="appointments", hospital_id=appt.get("hospital_id"))
    updated.pop("_id", None)
    return updated


def request_patient_reschedule(user: dict, appt_id: str, requested_time: str, reason: str = "") -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    appt = _db().appointment_slots.find_one({"$or": [{"_id": appt_id}, {"id": appt_id}], "patient_id": pid})
    if not appt:
        raise HTTPException(404, "Appointment not found")
    updated = _db().appointment_slots.find_one_and_update(
        {"_id": appt["_id"]},
        {"$set": {
            "status": "reschedule_requested",
            "requested_time": requested_time.strip(),
            "reschedule_reason": reason.strip(),
            "updated_at": _now(),
        }},
        return_document=ReturnDocument.AFTER,
    )
    _create_patient_notification(pid, user.get("email"), "appointment", "Reschedule Requested", f"Requested new time {requested_time} for {appt.get('reference', appt_id)}.", link_tab="appointments", hospital_id=appt.get("hospital_id"))
    updated.pop("_id", None)
    return updated


def get_patient_appointment_queue_status(user: dict, appt_id: str) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    appt = _db().appointment_slots.find_one({"$or": [{"_id": appt_id}, {"id": appt_id}], "patient_id": pid}, {"_id": 0})
    if not appt:
        raise HTTPException(404, "Appointment not found")
    q_entry = _db().queue_entries.find_one({"appointment_id": appt["id"]}, {"_id": 0})
    if not q_entry:
        return {"appointment_id": appt["id"], "in_queue": False, "status": appt.get("status"), "message": "Not checked in at hospital reception yet."}
    ahead = _db().queue_entries.count_documents({
        "hospital_id": q_entry.get("hospital_id"),
        "department": q_entry.get("department"),
        "status": "waiting",
        "created_at": {"$lt": q_entry.get("created_at", "")},
    })
    return {"appointment_id": appt["id"], "in_queue": True, "queue_entry": q_entry, "patients_ahead": ahead}


# ---------------------------------------------------------------------------
# 5. Medical Records & Secure Viewer
# ---------------------------------------------------------------------------

def list_patient_records(user: dict, category: str = "") -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    q: dict[str, Any] = {"patient": pid, "status": {"$ne": "archived"}}
    if category.strip() and category.strip() != "All Records":
        q["category"] = category.strip()
    rows = clean(_db().documents.find(q, {"_id": 0, "original_pdf": 0, "pages": 0}).sort("uploaded_at", -1).limit(200))
    for r in rows:
        r.setdefault("category", "Other Medical Records")
        r.setdefault("uploaded_by_role", "patient")
        r.setdefault("ai_status", "AI_ANALYSED" if r.get("extracted_labs") else "UPLOADED")
        r.setdefault("doctor_review_status", "REVIEWED" if r.get("labs_verified") else "PENDING_DOCTOR_REVIEW")
    return rows


def get_patient_record_detail(user: dict, record_id: str) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    doc = _db().documents.find_one({"id": record_id, "patient": pid, "status": {"$ne": "archived"}}, {"_id": 0, "original_pdf": 0})
    if not doc:
        raise HTTPException(404, "Medical record not found")
    return doc


def get_patient_record_file(user: dict, record_id: str) -> tuple[bytes, str, str]:
    pid, _ = _patient_scope(user)
    doc = _db().documents.find_one({"id": record_id, "patient": pid, "status": {"$ne": "archived"}}, {"name": 1, "original_pdf": 1, "content_type": 1})
    if not doc or not doc.get("original_pdf"):
        raise HTTPException(404, "Original document file unavailable")
    return bytes(doc["original_pdf"]), doc.get("name") or f"record_{record_id}.pdf", doc.get("content_type") or "application/pdf"


def get_patient_record_analysis(user: dict, record_id: str, language: str = "en") -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    doc = _db().documents.find_one({"id": record_id, "patient": pid, "status": {"$ne": "archived"}}, {"_id": 0, "original_pdf": 0})
    if not doc:
        raise HTTPException(404, "Medical record not found")
    summary = summarize_document(doc, language=language)
    return {
        "record_id": record_id,
        "name": doc.get("name"),
        "category": doc.get("category"),
        "ai_status": doc.get("ai_status", "AI_ANALYSED"),
        "doctor_review_status": doc.get("doctor_review_status", "PENDING_DOCTOR_REVIEW"),
        "extracted_labs": doc.get("extracted_labs", []),
        "summary": summary,
    }


def delete_patient_record(user: dict, record_id: str) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    doc = _db().documents.find_one({"id": record_id, "patient": pid})
    if not doc:
        raise HTTPException(404, "Medical record not found")
    if doc.get("uploaded_by_role") == "doctor" or doc.get("doctor_review_status") == "REVIEWED":
        raise HTTPException(403, "Doctor-uploaded or doctor-reviewed medical records are retained under clinical retention policy.")
    _db().documents.update_one({"id": record_id, "patient": pid}, {"$set": {"status": "archived", "archived_at": _now()}})
    log_audit(_db(), user, "patient_archive_record", "document", record_id)
    return {"id": record_id, "status": "archived"}


# ---------------------------------------------------------------------------
# 6. Medical History, Prescriptions & Consultations
# ---------------------------------------------------------------------------

def get_patient_medical_history(user: dict) -> dict[str, Any]:
    pid, patient = _patient_scope(user)
    personal = patient.get("medical_history") or {}
    doctor_conditions = clean(_db().conditions.find({"PATIENT": pid}, {"_id": 0}).sort("START", -1).limit(50))
    prescriptions = clean(_db().prescriptions.find({"patient_id": pid}, {"_id": 0}).sort("created_at", -1).limit(50))
    consultations = clean(_db().consultations.find({"patient_id": pid, "status": "finalised", "shared_with_patient": {"$ne": False}}, {"_id": 0}).sort("created_at", -1).limit(50))
    medications = clean(_db().medications.find({"PATIENT": pid}, {"_id": 0}).sort("START", -1).limit(50))
    return {
        "personal": {
            "patient_conditions": personal.get("patient_conditions", []),
            "allergies": personal.get("allergies", []),
            "surgeries": personal.get("surgeries", []),
            "hospitalisations": personal.get("hospitalisations", []),
            "family_history": personal.get("family_history", []),
            "lifestyle_notes": personal.get("lifestyle_notes", ""),
        },
        "doctor_confirmed_conditions": doctor_conditions,
        "prescriptions": prescriptions,
        "medications_record": medications,
        "consultations": consultations,
        "timeline": get_patient_medical_timeline(user),
    }


def update_patient_medical_history(user: dict, data: dict[str, Any]) -> dict[str, Any]:
    pid, patient = _patient_scope(user)
    current = dict(patient.get("medical_history") or {})
    for key in ("patient_conditions", "allergies", "surgeries", "hospitalisations", "family_history", "lifestyle_notes"):
        if key in data and data[key] is not None:
            current[key] = data[key]
    current["updated_at"] = _now()
    _db().patients.update_one({"_id": pid}, {"$set": {"medical_history": current}})
    log_audit(_db(), user, "patient_update_history", "patient", pid)
    return current


def get_patient_medical_timeline(user: dict) -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    events: list[dict[str, Any]] = []
    for d in _db().documents.find({"patient": pid, "status": {"$ne": "archived"}}, {"_id": 0, "id": 1, "name": 1, "category": 1, "uploaded_by_role": 1, "uploaded_at": 1}).limit(50):
        events.append({"date": str(d.get("uploaded_at", ""))[:10], "type": "report", "title": f"{d.get('category', 'Report')} uploaded: {d.get('name')}", "source": d.get("uploaded_by_role", "patient")})
    for c in _db().consultations.find({"patient_id": pid, "status": "finalised"}, {"_id": 0, "doctor_name": 1, "diagnosis": 1, "created_at": 1}).limit(50):
        events.append({"date": str(c.get("created_at", ""))[:10], "type": "consultation", "title": f"Consultation with {c.get('doctor_name', 'Doctor')}: {c.get('diagnosis') or 'Clinical review'}", "source": "doctor"})
    for rx in _db().prescriptions.find({"patient_id": pid}, {"_id": 0, "doctor_name": 1, "medicines": 1, "created_at": 1}).limit(50):
        names = ", ".join(m.get("name", "") for m in (rx.get("medicines") or [])[:3])
        events.append({"date": str(rx.get("created_at", ""))[:10], "type": "prescription", "title": f"Prescription by {rx.get('doctor_name', 'Doctor')}: {names or 'Medications'}", "source": "doctor"})
    for f in _db().follow_ups.find({"patient_id": pid}, {"_id": 0, "doctor_name": 1, "recommended_date": 1, "status": 1}).limit(30):
        events.append({"date": str(f.get("recommended_date", ""))[:10], "type": "follow_up", "title": f"Follow-up ({f.get('status', 'pending')}) with {f.get('doctor_name', 'Doctor')}", "source": "doctor"})
    events.sort(key=lambda e: e.get("date", ""), reverse=True)
    return events


def list_patient_prescriptions(user: dict, *, active_only: bool = False) -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    q: dict[str, Any] = {"patient_id": pid}
    if active_only:
        q["status"] = "ACTIVE"
    return clean(_db().prescriptions.find(q, {"_id": 0}).sort("created_at", -1).limit(100))


def get_patient_prescription_detail(user: dict, rx_id: str) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    rx = _db().prescriptions.find_one({"$or": [{"_id": rx_id}, {"id": rx_id}], "patient_id": pid}, {"_id": 0})
    if not rx:
        raise HTTPException(404, "Prescription not found")
    return rx


def render_patient_prescription_pdf(user: dict, rx_id: str) -> bytes:
    rx = get_patient_prescription_detail(user, rx_id)
    hospital = _db().hospitals.find_one({"_id": rx.get("hospital_id")}) if rx.get("hospital_id") else None
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "HealthVerse AI - Patient Prescription Copy", ln=True)
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 6, f"Hospital: {(hospital or {}).get('name', 'HealthVerse Partner Hospital')} | Date: {str(rx.get('finalised_at') or rx.get('created_at', ''))[:10]}", ln=True)
    pdf.cell(0, 6, f"Prescription ID: {rx['id']} | Status: {rx.get('status', 'ACTIVE')}", ln=True)
    pdf.cell(0, 6, f"Prescribing Physician: {rx.get('doctor_name', '')} ({rx.get('doctor_qualification', '')})", ln=True)
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Medications:", ln=True)
    pdf.set_font("Helvetica", size=10)
    for idx, med in enumerate(rx.get("medicines", []), start=1):
        line = f"{idx}. {med.get('name', '')} - {med.get('dosage', '')} | {med.get('frequency', '')} | {med.get('duration', '')}"
        pdf.multi_cell(0, 6, line.encode("latin-1", "replace").decode("latin-1"))
        if med.get("instructions"):
            pdf.multi_cell(0, 5, f"   Instructions: {med['instructions']}".encode("latin-1", "replace").decode("latin-1"))
    if rx.get("notes"):
        pdf.ln(4)
        pdf.multi_cell(0, 6, f"Doctor Notes: {rx['notes']}".encode("latin-1", "replace").decode("latin-1"))
    out = pdf.output(dest="S")
    return out.encode("latin-1") if isinstance(out, str) else bytes(out)


def list_patient_consultations(user: dict) -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    return clean(_db().consultations.find(
        {"patient_id": pid, "status": "finalised", "shared_with_patient": {"$ne": False}},
        {"_id": 0},
    ).sort("created_at", -1).limit(100))


def get_patient_consultation_detail(user: dict, consultation_id: str) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    c = _db().consultations.find_one(
        {"$or": [{"_id": consultation_id}, {"id": consultation_id}], "patient_id": pid, "status": "finalised"},
        {"_id": 0},
    )
    if not c:
        raise HTTPException(404, "Consultation not found")
    return c


# ---------------------------------------------------------------------------
# 7. AI Health Assistant (RAG Strictly Scoped to Authenticated Patient)
# ---------------------------------------------------------------------------

def ask_patient_ai(user: dict, question: str, report_ids: list[str] | None = None, conversation_id: str | None = None) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    q_filter: dict[str, Any] = {"patient": pid, "status": {"$ne": "archived"}}
    if report_ids:
        q_filter["id"] = {"$in": report_ids}
    docs = clean(_db().documents.find(q_filter, {"_id": 0, "original_pdf": 0}).sort("uploaded_at", -1).limit(50))
    rag_res = grounded_qa(docs, question)

    sources = [
        {"reportId": d["id"], "reportName": d.get("name", "Medical Record"), "reportDate": str(d.get("report_date") or d.get("uploaded_at", ""))[:10]}
        for d in docs[:5]
    ]
    payload = {
        "answer": rag_res.get("answer", "No medical reports were found to answer this question yet."),
        "sources": sources,
        "citations": rag_res.get("citations", []),
        "requiresDoctorReview": True,
        "limitations": [
            "This explanation is grounded only in your authorised HealthVerse records and is not a medical diagnosis.",
            "Please consult your doctor before making treatment or medication changes.",
        ],
    }
    cid = conversation_id or uuid.uuid4().hex
    _db().ai_interactions.insert_one({
        "_id": uuid.uuid4().hex,
        "id": uuid.uuid4().hex,
        "conversation_id": cid,
        "patient_id": pid,
        "user_uid": user["sub"],
        "mode": "patient_rag_ask",
        "question": question.strip(),
        "report_ids": report_ids or [],
        "response": payload,
        "created_at": _now(),
    })
    log_audit(_db(), user, "patient_ai_ask", "patient", pid)
    return {"conversationId": cid, **payload}


def compare_patient_reports(user: dict, report_ids: list[str]) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    if len(report_ids) < 2:
        raise HTTPException(422, "Select at least two reports to compare")
    docs = clean(_db().documents.find({"patient": pid, "id": {"$in": report_ids}, "status": {"$ne": "archived"}}, {"_id": 0, "original_pdf": 0}).sort("report_date", 1))
    if len(docs) < 2:
        raise HTTPException(404, "Selected reports not found in your account")

    lab_index: dict[str, dict[str, Any]] = {}
    for d in docs:
        r_date = str(d.get("report_date") or d.get("uploaded_at", ""))[:10]
        for lab in d.get("extracted_labs") or []:
            key = str(lab.get("test") or lab.get("name") or lab.get("code") or "").strip()
            if not key:
                continue
            lab_index.setdefault(key, {"test": key, "unit": lab.get("unit", ""), "values": []})["values"].append({
                "reportId": d["id"],
                "reportName": d.get("name"),
                "date": r_date,
                "value": lab.get("value"),
                "verified": bool(lab.get("verified")),
            })
    comparisons = [v for v in lab_index.values() if len(v["values"]) >= 1]
    return {
        "reports": [{"id": d["id"], "name": d.get("name"), "date": str(d.get("report_date") or d.get("uploaded_at", ""))[:10]} for d in docs],
        "comparisons": comparisons,
        "missing_extracted_labs": [d["name"] for d in docs if not d.get("extracted_labs")],
        "limitations": ["Comparison reflects extracted laboratory values only and is not a confirmed diagnosis."],
    }


def list_patient_ai_history(user: dict) -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    return clean(_db().ai_interactions.find({"patient_id": pid, "user_uid": user["sub"]}, {"_id": 0}).sort("created_at", -1).limit(40))


# ---------------------------------------------------------------------------
# 8. HealthTwin & Lifestyle What-if Simulator
# ---------------------------------------------------------------------------

def get_healthtwin_completeness(user: dict) -> dict[str, Any]:
    pid, patient = _patient_scope(user)
    hist = patient.get("medical_history") or {}
    checks = [
        {"item": "Medical History", "available": bool(hist.get("allergies") or hist.get("patient_conditions") or _db().conditions.find_one({"PATIENT": pid}))},
        {"item": "Blood / Medical Reports", "available": bool(_db().documents.find_one({"patient": pid, "status": {"$ne": "archived"}}))},
        {"item": "Blood Pressure", "available": bool(_db().observations.find_one({"PATIENT": pid, "CODE": "8480-6"}))},
        {"item": "Blood Glucose / Labs", "available": bool(_db().observations.find_one({"PATIENT": pid, "CODE": {"$in": ["2339-0", "4548-4"]}}))},
        {"item": "Lifestyle Information", "available": bool(patient.get("lifestyle_profile"))},
        {"item": "Medication History", "available": bool(_db().prescriptions.find_one({"patient_id": pid}) or _db().medications.find_one({"PATIENT": pid}))},
        {"item": "Recent Consultation", "available": bool(_db().consultations.find_one({"patient_id": pid, "status": "finalised"}))},
    ]
    avail = sum(1 for c in checks if c["available"])
    return {"items": checks, "available_count": avail, "total_count": len(checks), "completeness_pct": round(100 * avail / len(checks))}


def get_patient_healthtwin_overview(user: dict, *, force_refresh: bool = False) -> dict[str, Any]:
    pid, patient = _patient_scope(user)
    twin = get_or_update_twin(pid) if force_refresh else (_db().twin_states.find_one({"patient": pid}, {"_id": 0}, sort=[("created_at", -1)]) or get_or_update_twin(pid))
    state = twin.get("state") or {}
    _, _, n_missing_core = compute_patient_state(pid)
    risks = twin.get("risks") or score_twin_risks(pid, state, n_missing_core)
    return {
        "twin": twin,
        "risks": risks,
        "completeness": get_healthtwin_completeness(user),
        "lifestyle_profile": patient.get("lifestyle_profile") or {},
        "verification_statuses": ["Patient Provided", "AI Extracted", "Doctor Reviewed", "Doctor Confirmed"],
    }


def get_patient_healthtwin_trends(user: dict, period: str = "all") -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    forecast_res = forecast_patient_vitals(pid)
    cutoff = None
    days_map = {"7d": 7, "30d": 30, "3m": 90, "6m": 180, "1y": 365}
    if period in days_map:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days_map[period])).date().isoformat()
    if cutoff:
        for info in (forecast_res.get("forecasts") or {}).values():
            info["history"] = [pt for pt in (info.get("history") or []) if pt.get("date", "") >= cutoff]
    return {**forecast_res, "period": period}


def get_lifestyle_profile(user: dict) -> dict[str, Any]:
    _, patient = _patient_scope(user)
    return patient.get("lifestyle_profile") or {
        "daily_steps": 5000,
        "sleep_hours": 7,
        "exercise_frequency": "moderate",
        "diet_quality": "balanced",
        "smoking_status": "never",
        "alcohol_units_week": 0,
        "weight_goal_kg": 70,
    }


def update_lifestyle_profile(user: dict, data: dict[str, Any]) -> dict[str, Any]:
    pid, patient = _patient_scope(user)
    merged = {**(patient.get("lifestyle_profile") or {}), **{k: v for k, v in data.items() if v is not None}, "updated_at": _now()}
    _db().patients.update_one({"_id": pid}, {"$set": {"lifestyle_profile": merged}})
    return merged


def run_lifestyle_simulation(user: dict, scenario: dict[str, Any]) -> dict[str, Any]:
    pid, patient = _patient_scope(user)
    base_state, _, n_missing_core = compute_patient_state(pid)
    base_risks = score_twin_risks(pid, base_state, n_missing_core)
    cur_lifestyle = get_lifestyle_profile(user)

    steps = float(scenario.get("daily_steps", cur_lifestyle.get("daily_steps", 5000)))
    sleep_h = float(scenario.get("sleep_hours", cur_lifestyle.get("sleep_hours", 7)))
    smoking = str(scenario.get("smoking_status", cur_lifestyle.get("smoking_status", "never"))).lower()
    diet = str(scenario.get("diet_quality", cur_lifestyle.get("diet_quality", "balanced"))).lower()

    # Non-mutating causal adjustment layered onto HealthTwin baseline
    sim_state = dict(base_state)
    if sim_state.get("sbp") is not None:
        step_delta = max(-10.0, min(6.0, (5000.0 - steps) / 1000.0 * 1.4))
        sleep_delta = 2.0 if sleep_h < 6 else (-1.5 if 7 <= sleep_h <= 9 else 0.0)
        sim_state["sbp"] = round(float(sim_state["sbp"]) + step_delta + sleep_delta, 1)
    if sim_state.get("bmi") is not None and steps >= 8000 and diet in {"balanced", "mediterranean", "high_fiber"}:
        sim_state["bmi"] = round(max(18.5, float(sim_state["bmi"]) - 0.8), 2)
    sim_state["smoking"] = 1.0 if smoking == "current" else 0.0

    sim_risks = score_twin_risks(pid, sim_state, n_missing_core)
    causal_note = estimate_lifestyle_causal_adjustment(base_state, sim_state)
    return {
        "baseline_lifestyle": cur_lifestyle,
        "scenario_lifestyle": scenario,
        "baseline_state": base_state,
        "simulated_state": sim_state,
        "baseline_risks": base_risks,
        "simulated_risks": sim_risks,
        "causal_adjustment": causal_note,
        "assumptions": [
            "Simulation estimates directional sensitivity from HealthTwin state and does not modify your clinical medical record.",
            "Actual outcomes depend on clinician care, genetics, and adherence.",
        ],
    }


def save_lifestyle_scenario(user: dict, name: str, scenario: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    sid = uuid.uuid4().hex
    doc = {"_id": sid, "id": sid, "patient_id": pid, "name": name.strip() or "Scenario", "scenario": scenario, "result": result, "created_at": _now()}
    _db().healthtwin_scenarios.insert_one(doc)
    doc.pop("_id", None)
    return doc


def list_lifestyle_scenarios(user: dict) -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    return clean(_db().healthtwin_scenarios.find({"patient_id": pid}, {"_id": 0}).sort("created_at", -1).limit(30))


def delete_lifestyle_scenario(user: dict, scenario_id: str) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    res = _db().healthtwin_scenarios.delete_one({"id": scenario_id, "patient_id": pid})
    if res.deleted_count == 0:
        raise HTTPException(404, "Scenario not found")
    return {"id": scenario_id, "deleted": True}


# ---------------------------------------------------------------------------
# 9. Manual Health Tracking
# ---------------------------------------------------------------------------

def add_patient_measurement(user: dict, data: dict[str, Any]) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    code = data["code"].strip()
    if code not in MEASUREMENT_META:
        raise HTTPException(422, f"Unsupported measurement code '{code}'")
    label, unit, lo, hi = MEASUREMENT_META[code]
    val = float(data["value"])
    if not (lo <= val <= hi):
        raise HTTPException(422, f"{label} must be between {lo} and {hi} {unit}")
    mid = uuid.uuid4().hex
    recorded_at = (data.get("recorded_at") or _now()).strip()
    doc = {
        "_id": mid,
        "id": mid,
        "PATIENT": pid,
        "CODE": code,
        "DESCRIPTION": label,
        "VALUE": val,
        "UNITS": data.get("unit") or unit,
        "DATE": recorded_at,
        "notes": data.get("notes", "").strip(),
        "source": "patient_entered",
        "created_by": user["sub"],
    }
    _db().observations.insert_one(doc)
    try:
        get_or_update_twin(pid)
    except Exception:
        pass
    doc.pop("_id", None)
    return doc


def list_patient_measurements(user: dict, code: str = "") -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    q: dict[str, Any] = {"PATIENT": pid}
    if code.strip():
        q["CODE"] = code.strip()
    rows = clean(_db().observations.find(q, {"_id": 0}).sort("DATE", -1).limit(200))
    for r in rows:
        r.setdefault("source", "doctor_recorded" if r.get("ENCOUNTER") else "patient_entered")
        if r.get("CODE") in MEASUREMENT_META and not r.get("DESCRIPTION"):
            r["DESCRIPTION"] = MEASUREMENT_META[r["CODE"]][0]
    return rows


def update_patient_measurement(user: dict, obs_id: str, data: dict[str, Any]) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    existing = _db().observations.find_one({"id": obs_id, "PATIENT": pid})
    if not existing:
        raise HTTPException(404, "Measurement entry not found")
    if existing.get("source") != "patient_entered":
        raise HTTPException(403, "Doctor-recorded clinical measurements cannot be modified by patient")
    updates: dict[str, Any] = {}
    if data.get("value") is not None:
        updates["VALUE"] = float(data["value"])
    if data.get("notes") is not None:
        updates["notes"] = data["notes"].strip()
    if data.get("recorded_at"):
        updates["DATE"] = data["recorded_at"].strip()
    updated = _db().observations.find_one_and_update({"id": obs_id, "PATIENT": pid}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    updated.pop("_id", None)
    return updated


def delete_patient_measurement(user: dict, obs_id: str) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    existing = _db().observations.find_one({"id": obs_id, "PATIENT": pid})
    if not existing:
        raise HTTPException(404, "Measurement entry not found")
    if existing.get("source") != "patient_entered":
        raise HTTPException(403, "Doctor-recorded measurements are retained in the clinical record")
    _db().observations.delete_one({"id": obs_id, "PATIENT": pid})
    return {"id": obs_id, "deleted": True}


# ---------------------------------------------------------------------------
# 10. Follow-ups, Notifications, Profile & Privacy
# ---------------------------------------------------------------------------

def list_patient_follow_ups(user: dict) -> list[dict[str, Any]]:
    pid, _ = _patient_scope(user)
    return clean(_db().follow_ups.find({"patient_id": pid}, {"_id": 0}).sort("recommended_date", 1).limit(100))


def list_patient_notifications(user: dict) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    q = {"$or": [{"patient_id": pid}, {"recipient_email": user.get("email", "").lower(), "recipient_role": "patient"}]}
    rows = clean(_db().notifications.find(q, {"_id": 0}).sort("created_at", -1).limit(100))
    unread = sum(1 for r in rows if not r.get("read"))
    return {"notifications": rows, "unread_count": unread}


def mark_patient_notification_read(user: dict, notif_id: str | None = None) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    q: dict[str, Any] = {"$or": [{"patient_id": pid}, {"recipient_email": user.get("email", "").lower(), "recipient_role": "patient"}]}
    if notif_id:
        q["id"] = notif_id
    res = _db().notifications.update_many(q, {"$set": {"read": True, "read_at": _now()}})
    return {"updated": res.modified_count}


def get_patient_profile_data(user: dict) -> dict[str, Any]:
    _, patient = _patient_scope(user)
    return _patient_summary_fields(user, patient)


def update_patient_profile_data(user: dict, data: dict[str, Any]) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    user_updates: dict[str, Any] = {}
    patient_updates: dict[str, Any] = {}
    if data.get("full_name"):
        user_updates["full_name"] = data["full_name"].strip()
        parts = data["full_name"].strip().split(None, 1)
        patient_updates["FIRST"] = parts[0]
        patient_updates["LAST"] = parts[1] if len(parts) > 1 else ""
    for uf, pf in [("phone", "PHONE"), ("date_of_birth", "BIRTHDATE"), ("gender", "GENDER"), ("address", "ADDRESS")]:
        if data.get(uf) is not None:
            user_updates[uf] = str(data[uf]).strip()
            patient_updates[pf] = str(data[uf]).strip()
    if data.get("blood_group") is not None:
        patient_updates["blood_group"] = str(data["blood_group"]).strip()
    if data.get("photo_url") is not None:
        user_updates["photo_url"] = str(data["photo_url"]).strip()
        patient_updates["photo_url"] = str(data["photo_url"]).strip()
    if data.get("notification_preferences") is not None:
        patient_updates["notification_preferences"] = data["notification_preferences"]

    if user_updates:
        _db().users.update_one({"_id": user["sub"]}, {"$set": user_updates})
    if patient_updates:
        _db().patients.update_one({"_id": pid}, {"$set": patient_updates})
    return get_patient_profile_data(user)


def update_patient_emergency_contact(user: dict, data: dict[str, Any]) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    ec = {"name": data.get("name", "").strip(), "relationship": data.get("relationship", "").strip(), "phone": data.get("phone", "").strip()}
    _db().patients.update_one({"_id": pid}, {"$set": {"emergency_contact": ec}})
    return ec


def get_patient_privacy_permissions(user: dict) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    consents = list_consents(pid, user)
    doctors = clean(_db().doctors.find({"status": {"$ne": "archived"}}, {"_id": 0, "id": 1, "user_id": 1, "email": 1, "full_name": 1, "specialization": 1, "hospital_id": 1}).limit(100))
    return {"consents": consents, "doctors": doctors}


def grant_patient_doctor_access(user: dict, grantee_ref: str, scope: str = "passport_read_and_verify", purpose: str = "treatment", expires_hours: int = 168) -> dict[str, Any]:
    pid, _ = _patient_scope(user)
    ref = grantee_ref.strip()
    if "@" in ref:
        email = ref.lower()
    else:
        doc = _db().doctors.find_one({"$or": [{"_id": ref}, {"user_id": ref}]}) or _db().users.find_one({"_id": ref})
        if not doc or not doc.get("email"):
            raise HTTPException(404, "Selected doctor account not found")
        email = doc["email"].strip().lower()
    clean_scope = scope if scope in {"passport_and_twin_read", "passport_read_and_verify"} else "passport_read_and_verify"
    body = ConsentInput(patient_id=pid, grantee_email=email, scope=clean_scope, purpose=purpose, expires_hours=expires_hours)
    return grant_consent(body, user)


def revoke_patient_doctor_access(user: dict, consent_id: str) -> dict[str, Any]:
    _patient_scope(user)
    return revoke_consent(consent_id, user)
