"""Doctor Portal service: appointments, consented patient records, reports, AI assistant, queue, consultations, prescriptions (PDF), follow-ups, schedule, notifications, analytics, and profile."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from fpdf import FPDF
from pymongo import ReturnDocument

from backend.app.core import database as database_mod
from backend.app.core.security import assert_patient_access, log_audit
from backend.app.modules.health_passport.service import get_passport_records
from backend.app.modules.healthtwin.service import get_or_update_twin
from backend.app.modules.notifications.service import send_email_notification
from backend.app.repositories.mongo_repo import clean
from ml.rag.generation import grounded_qa, summarize_document


def _db():
    return database_mod.db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_prefix() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _require_doctor(user: dict) -> dict:
    if user.get("role") != "doctor":
        raise HTTPException(403, "Doctor workspace access required")
    return user


def _doctor_identity_set(user: dict) -> tuple[list[str], dict | None]:
    """Return all doctor IDs associated with this user (Firebase uid + admin-created db.doctors id) and doctor profile."""
    _require_doctor(user)
    uid = user["sub"]
    email = (user.get("email") or "").strip().lower()
    profile = _db().doctors.find_one({"$or": [{"user_id": uid}, {"email": email}], "status": {"$ne": "archived"}})
    if profile and not profile.get("user_id"):
        _db().doctors.update_one({"_id": profile["_id"]}, {"$set": {"user_id": uid, "updated_at": _now()}})
        profile["user_id"] = uid
    ids = [uid]
    if profile and profile.get("id"):
        ids.append(profile["id"])
    return list(dict.fromkeys(ids)), profile


def _doctor_hospital_ids(user: dict, profile: dict | None, requested_hospital_id: str | None = None) -> tuple[list[str], str | None]:
    ids: list[str] = []
    if user.get("hospital_id"):
        ids.append(str(user["hospital_id"]))
    if profile:
        if profile.get("hospital_id"):
            ids.append(str(profile["hospital_id"]))
        for hid in profile.get("hospital_ids") or []:
            if hid:
                ids.append(str(hid))
    for assign in _db().doctor_assignments.find({"doctor_id": {"$in": [user["sub"], *( [profile["id"]] if profile else [] )]}, "status": "active"}, {"hospital_id": 1}):
        if assign.get("hospital_id"):
            ids.append(str(assign["hospital_id"]))
    allowed = list(dict.fromkeys(ids))
    if requested_hospital_id:
        req = requested_hospital_id.strip()
        if req not in allowed:
            raise HTTPException(403, "You are not assigned to this hospital")
        return allowed, req
    return allowed, None


def _appt_scope(user: dict, hospital_id: str | None = None) -> dict[str, Any]:
    doc_ids, profile = _doctor_identity_set(user)
    allowed_hids, active_hid = _doctor_hospital_ids(user, profile, hospital_id)
    q: dict[str, Any] = {"doctor_id": {"$in": doc_ids}, "status": {"$ne": "available"}}
    if active_hid:
        q["hospital_id"] = active_hid
    elif allowed_hids:
        q["hospital_id"] = {"$in": allowed_hids}
    return q


def _notify_patient_or_admin(hospital_id: str | None, recipient_email: str | None, template: str, title: str, ctx: dict[str, Any], actor_uid: str) -> None:
    nid = uuid.uuid4().hex
    _db().notifications.insert_one({
        "_id": nid,
        "id": nid,
        "hospital_id": hospital_id,
        "recipient_email": (recipient_email or "").lower(),
        "recipient_role": "patient",
        "type": template,
        "title": title,
        "read": False,
        "created_at": _now(),
    })
    if recipient_email and "@" in recipient_email:
        try:
            send_email_notification(recipient_email, template, ctx, hospital_id=hospital_id, actor_uid=actor_uid)
        except Exception:
            pass


def _create_doctor_notification(doctor_uid: str, hospital_id: str | None, category: str, title: str, message: str, link_type: str = "", link_id: str = "") -> None:
    nid = uuid.uuid4().hex
    _db().doctor_notifications.insert_one({
        "_id": nid,
        "id": nid,
        "doctor_uid": doctor_uid,
        "hospital_id": hospital_id,
        "category": category,
        "title": title,
        "message": message,
        "link_type": link_type,
        "link_id": link_id,
        "read": False,
        "created_at": _now(),
    })


def _mask_phone(phone: str | None) -> str:
    s = (phone or "").strip()
    if len(s) <= 4:
        return s or "—"
    return f"{'*' * (len(s) - 4)}{s[-4:]}"


def _calc_age(birthdate: Any) -> int | None:
    if not birthdate:
        return None
    try:
        dob = datetime.fromisoformat(str(birthdate)[:10]).date()
        today = datetime.now(timezone.utc).date()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 1. Profile, Hospitals & Settings
# ---------------------------------------------------------------------------

def get_doctor_profile(user: dict) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    allowed_hids, _ = _doctor_hospital_ids(user, profile)
    hospitals = clean(_db().hospitals.find({"_id": {"$in": allowed_hids}, "status": {"$ne": "archived"}}, {"_id": 0})) if allowed_hids else []
    db_user = _db().users.find_one({"_id": user["sub"]}, {"_id": 0, "password_hash": 0}) or {}
    return {
        "id": profile["id"] if profile else user["sub"],
        "user_id": user["sub"],
        "email": user["email"],
        "full_name": (profile or {}).get("full_name") or db_user.get("full_name") or user["email"].split("@")[0].title(),
        "phone": (profile or {}).get("phone") or db_user.get("phone", ""),
        "gender": (profile or {}).get("gender") or db_user.get("gender", ""),
        "specialization": (profile or {}).get("specialization", "General Medicine"),
        "qualification": (profile or {}).get("qualification", "MBBS, MD"),
        "license_number": (profile or {}).get("license_number", ""),
        "experience_years": (profile or {}).get("experience_years", 0),
        "languages": (profile or {}).get("languages", ["English"]),
        "bio": (profile or {}).get("bio", ""),
        "photo_url": (profile or {}).get("photo_url") or db_user.get("photo_url", ""),
        "department_name": (profile or {}).get("department_name", "General"),
        "verification_status": (profile or {}).get("verification_status", "verified" if allowed_hids else "pending"),
        "consultation_fee": (profile or {}).get("consultation_fee", 500),
        "hospitals": hospitals,
        "hospital_ids": allowed_hids,
        "settings": (profile or {}).get("settings") or {
            "email_alerts": True,
            "queue_sound": True,
            "default_slot_min": 15,
            "availability_status": "available",
        },
        "doc_ids": doc_ids,
    }


def update_doctor_profile(user: dict, data: dict[str, Any]) -> dict:
    _, profile = _doctor_identity_set(user)
    allowed = {"full_name", "phone", "gender", "bio", "languages", "photo_url"}
    updates = {k: v for k, v in data.items() if k in allowed and v is not None}
    updates["updated_at"] = _now()
    if profile:
        _db().doctors.update_one({"_id": profile["_id"]}, {"$set": updates})
    _db().users.update_one({"_id": user["sub"]}, {"$set": {k: v for k, v in updates.items() if k in {"full_name", "phone", "photo_url", "gender", "updated_at"}}})
    log_audit(_db(), user, "doctor_update_profile", "doctor", user["sub"])
    return get_doctor_profile(user)


def update_doctor_settings(user: dict, settings_data: dict[str, Any]) -> dict:
    _, profile = _doctor_identity_set(user)
    current = (profile or {}).get("settings") or {}
    merged = {**current, **{k: v for k, v in settings_data.items() if v is not None}}
    if profile:
        _db().doctors.update_one({"_id": profile["_id"]}, {"$set": {"settings": merged, "updated_at": _now()}})
    else:
        _db().users.update_one({"_id": user["sub"]}, {"$set": {"doctor_settings": merged, "updated_at": _now()}})
    return merged


# ---------------------------------------------------------------------------
# 2. Dashboard Overview
# ---------------------------------------------------------------------------

def get_dashboard(user: dict, hospital_id: str | None = None) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    allowed_hids, active_hid = _doctor_hospital_ids(user, profile, hospital_id)
    today = _today_prefix()
    scope = _appt_scope(user, hospital_id)

    all_appts = clean(_db().appointment_slots.find(scope, {"_id": 0, "consultation_note": 0}).sort("scheduled_at", 1).limit(300))
    today_appts = [a for a in all_appts if str(a.get("scheduled_at", "")).startswith(today)]
    upcoming_appts = [a for a in all_appts if str(a.get("scheduled_at", "")) >= today and a.get("status") in {"booked", "pending", "reschedule_requested"}]
    completed_today = sum(1 for a in today_appts if a.get("status") == "completed")

    q_filter: dict[str, Any] = {}
    if active_hid:
        q_filter["hospital_id"] = active_hid
    elif allowed_hids:
        q_filter["hospital_id"] = {"$in": allowed_hids}
    queue_entries = clean(_db().queue_entries.find(q_filter, {"_id": 0}).sort([("priority_rank", 1), ("created_at", 1)]).limit(200))
    # Include entries assigned to this doctor or hospital department when unassigned
    doc_dept = (profile or {}).get("department_name")
    relevant_queue = [
        q for q in queue_entries
        if not q.get("doctor_id") or q.get("doctor_id") in doc_ids or (doc_dept and q.get("department") == doc_dept)
    ]
    waiting_q = [q for q in relevant_queue if q.get("status") == "waiting"]
    current_q = next((q for q in relevant_queue if q.get("status") in {"called", "in_consultation"}), None)
    next_q = waiting_q[0] if waiting_q else None

    patient_ids = _accessible_patient_ids(user)
    pending_reports = _db().documents.count_documents({"patient": {"$in": patient_ids}, "labs_verified": False}) if patient_ids else 0
    follow_ups_due = _db().follow_ups.count_documents({"doctor_id": {"$in": doc_ids}, "status": {"$in": ["scheduled", "required"]}})

    ai_insights: list[dict[str, Any]] = []
    if pending_reports > 0:
        ai_insights.append({
            "type": "report_review",
            "title": f"{pending_reports} uploaded medical report(s) awaiting doctor verification",
            "detail": "Patients uploaded laboratory PDFs to their Health Passport. Review extracted metrics against original PDFs.",
            "disclaimer": "AI extraction suggestion — requires clinician verification.",
        })
    if follow_ups_due > 0:
        ai_insights.append({
            "type": "follow_up",
            "title": f"{follow_ups_due} patient follow-up(s) pending or scheduled",
            "detail": "Review overdue or upcoming follow-up plans to confirm continuity of care.",
            "disclaimer": "Operational decision support reminder.",
        })
    if len(waiting_q) > 0:
        emg = sum(1 for q in waiting_q if q.get("acuity") == "emergency")
        ai_insights.append({
            "type": "queue_triage",
            "title": f"{len(waiting_q)} patient(s) in queue ({emg} emergency-priority)",
            "detail": f"Estimated average waiting time ~{round(sum(q.get('estimated_wait_min', 10) for q in waiting_q) / len(waiting_q), 1)} min.",
            "disclaimer": "Hospital queue ML duration estimate.",
        })

    return {
        "profile": get_doctor_profile(user),
        "stats": {
            "todays_appointments": len(today_appts),
            "waiting_patients": len(waiting_q),
            "completed_consultations_today": completed_today,
            "total_patients": len(patient_ids),
            "follow_ups_required": follow_ups_due,
            "pending_reports": pending_reports,
            "upcoming_appointments": len(upcoming_appts),
        },
        "today_schedule": today_appts[:12],
        "live_queue_summary": {
            "current": current_q,
            "next": next_q,
            "waiting_count": len(waiting_q),
            "emergency_count": sum(1 for q in waiting_q if q.get("acuity") == "emergency"),
            "completed_count": sum(1 for q in relevant_queue if q.get("status") == "completed"),
            "avg_wait_min": round(sum(q.get("estimated_wait_min", 10) for q in waiting_q) / len(waiting_q), 1) if waiting_q else 0.0,
        },
        "ai_insights": ai_insights,
    }


# ---------------------------------------------------------------------------
# 3. Appointments Management
# ---------------------------------------------------------------------------

def list_doctor_appointments(
    user: dict,
    *,
    category: str | None = None,
    status: str | None = None,
    hospital_id: str | None = None,
    search: str | None = None,
) -> list[dict]:
    scope = _appt_scope(user, hospital_id)
    today = _today_prefix()
    if status and status != "all":
        scope["status"] = status
    elif category == "today":
        scope["scheduled_at"] = {"$regex": f"^{today}"}
    elif category == "upcoming":
        scope["scheduled_at"] = {"$gte": today}
        scope["status"] = {"$in": ["booked", "confirmed", "pending", "reschedule_requested"]}
    elif category == "pending":
        scope["status"] = {"$in": ["pending", "booked"]}
    elif category == "completed":
        scope["status"] = "completed"
    elif category == "cancelled":
        scope["status"] = {"$in": ["cancelled", "no_show"]}

    if search:
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        scope["$or"] = [{"reference": rx}, {"patient_name": rx}, {"department": rx}, {"reason": rx}]

    rows = clean(_db().appointment_slots.find(scope, {"_id": 0, "consultation_note": 0}).sort("scheduled_at", -1).limit(300))
    return rows


def get_doctor_appointment_detail(user: dict, appointment_id: str) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    appt = _db().appointment_slots.find_one({"_id": appointment_id, "doctor_id": {"$in": doc_ids}}, {"_id": 0})
    if not appt:
        raise HTTPException(404, "Appointment not found for this doctor")
    hospital = _db().hospitals.find_one({"_id": appt.get("hospital_id")}, {"_id": 0, "name": 1, "city": 1}) if appt.get("hospital_id") else None
    has_consent = bool(appt.get("patient_id")) and _doctor_has_patient_consent(user, appt["patient_id"])
    return {**appt, "hospital": hospital, "has_patient_consent": has_consent}


def update_doctor_appointment_status(user: dict, appointment_id: str, action: str, *, reason: str = "", requested_time: str = "") -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    existing = _db().appointment_slots.find_one({"_id": appointment_id, "doctor_id": {"$in": doc_ids}})
    if not existing:
        raise HTTPException(404, "Appointment not found for this doctor")

    updates: dict[str, Any] = {"updated_at": _now(), "updated_by_doctor": user["sub"]}
    if action == "confirm":
        updates["status"] = "confirmed"
        updates["confirmed_at"] = _now()
    elif action == "cancel":
        updates["status"] = "cancelled"
        updates["cancelled_at"] = _now()
        updates["cancellation_reason"] = reason.strip()
    elif action == "reschedule-request":
        updates["status"] = "reschedule_requested"
        updates["reschedule_reason"] = reason.strip()
        updates["requested_scheduled_at"] = requested_time.strip()
    elif action == "complete":
        updates["status"] = "completed"
        updates["service_completed_at"] = _now()
    else:
        raise HTTPException(422, "Unsupported appointment action")

    updated = _db().appointment_slots.find_one_and_update({"_id": appointment_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, f"doctor_appointment_{action}", "appointment_slot", appointment_id, details=reason)
    _notify_patient_or_admin(
        existing.get("hospital_id"),
        existing.get("patient_email"),
        "appointment_rescheduled" if action == "reschedule-request" else "appointment_confirmed",
        f"Appointment {action} ({existing.get('reference', '')})",
        {"reference": existing.get("reference", ""), "scheduled_at": requested_time or existing.get("scheduled_at", ""), "hospital_name": "HealthVerse Partner Hospital"},
        user["sub"],
    )
    updated.pop("_id", None)
    return updated


def get_calendar_appointments(user: dict, hospital_id: str | None = None, start_date: str | None = None, end_date: str | None = None) -> dict:
    scope = _appt_scope(user, hospital_id)
    if start_date or end_date:
        date_q: dict[str, str] = {}
        if start_date:
            date_q["$gte"] = start_date
        if end_date:
            date_q["$lte"] = f"{end_date}T23:59:59"
        scope["scheduled_at"] = date_q
    events = clean(_db().appointment_slots.find(scope, {"_id": 0, "consultation_note": 0}).sort("scheduled_at", 1).limit(500))
    doc_ids, _ = _doctor_identity_set(user)
    blocked = clean(_db().doctor_blocked_slots.find({"doctor_id": {"$in": doc_ids}}, {"_id": 0}).sort("date", 1).limit(100))
    schedules = clean(_db().doctor_schedules.find({"doctor_id": {"$in": doc_ids}, "status": {"$ne": "cancelled"}}, {"_id": 0}))
    return {"events": events, "blocked_slots": blocked, "schedules": schedules}


# ---------------------------------------------------------------------------
# 4. Accessible Patients & Longitudinal Profiles
# ---------------------------------------------------------------------------

def _doctor_has_patient_consent(user: dict, patient_id: str, action: str = "read_passport") -> bool:
    try:
        assert_patient_access(_db(), user, patient_id, action)
        return True
    except HTTPException:
        return False


def _accessible_patient_ids(user: dict) -> list[str]:
    doc_ids, _ = _doctor_identity_set(user)
    slot_pids = _db().appointment_slots.distinct(
        "patient_id",
        {"doctor_id": {"$in": doc_ids}, "patient_id": {"$exists": True, "$ne": None}, "status": {"$ne": "available"}},
    )
    consented_pids = _db().consents.distinct(
        "patient_id",
        {"grantee_id": user["sub"], "grantee_role": "doctor", "active": True},
    )
    return list(dict.fromkeys([*slot_pids, *consented_pids]))


def list_doctor_patients(user: dict, *, category: str = "all", search: str = "", hospital_id: str | None = None) -> list[dict]:
    doc_ids, _ = _doctor_identity_set(user)
    scope = _appt_scope(user, hospital_id)
    appts = clean(_db().appointment_slots.find(scope, {"_id": 0, "consultation_note": 0}).sort("scheduled_at", -1).limit(500))
    appt_by_pid: dict[str, list[dict]] = {}
    for a in appts:
        pid = a.get("patient_id")
        if pid:
            appt_by_pid.setdefault(pid, []).append(a)

    consented_pids = set(_db().consents.distinct("patient_id", {"grantee_id": user["sub"], "active": True}))
    all_pids = list(dict.fromkeys([*appt_by_pid.keys(), *consented_pids]))
    if not all_pids:
        return []

    follow_up_pids = set(_db().follow_ups.distinct("patient_id", {"doctor_id": {"$in": doc_ids}, "status": {"$in": ["scheduled", "required", "overdue"]}}))
    result: list[dict] = []
    today = _today_prefix()
    for pid in all_pids:
        pat = _db().patients.find_one({"$or": [{"_id": pid}, {"Id": pid}]}, {"_id": 0}) or {}
        op_pat = _db().operational_patients.find_one({"$or": [{"_id": pid}, {"patient_id": pid}]}, {"_id": 0}) or {}
        p_appts = appt_by_pid.get(pid, [])
        user_rec = _db().users.find_one({"patient_id": pid}, {"_id": 0, "full_name": 1, "email": 1}) or {}
        full_name = op_pat.get("full_name") or user_rec.get("full_name") or (p_appts[0].get("patient_name") if p_appts else None) or f"{pat.get('FIRST', '')} {pat.get('LAST', '')}".strip() or f"Patient {pid[-6:]}"
        age = op_pat.get("age") or _calc_age(pat.get("BIRTHDATE"))
        gender = op_pat.get("gender") or pat.get("GENDER") or "—"
        completed_visits = [a for a in p_appts if a.get("status") == "completed"]
        upcoming_visits = [a for a in p_appts if str(a.get("scheduled_at", "")) >= today and a.get("status") in {"booked", "confirmed"}]
        has_consent = pid in consented_pids
        report_count = _db().documents.count_documents({"patient": pid}) if has_consent else 0
        alerts = []
        if pid in follow_up_pids:
            alerts.append("Follow-up Required")
        if has_consent and _db().documents.count_documents({"patient": pid, "labs_verified": False}) > 0:
            alerts.append("Pending Lab Review")

        item = {
            "patient_id": pid,
            "patient_code": op_pat.get("patient_code") or f"PAT-{pid[-6:].upper()}",
            "full_name": full_name,
            "age": age,
            "gender": gender,
            "contact": _mask_phone(op_pat.get("phone") or pat.get("PHONE")),
            "last_visit": completed_visits[0].get("scheduled_at") if completed_visits else None,
            "next_appointment": upcoming_visits[-1].get("scheduled_at") if upcoming_visits else None,
            "visit_count": len(p_appts),
            "report_count": report_count,
            "has_consent": has_consent,
            "needs_follow_up": pid in follow_up_pids,
            "alerts": alerts,
        }
        if category == "new" and len(completed_visits) > 0:
            continue
        if category == "active" and not upcoming_visits:
            continue
        if category == "follow_up" and pid not in follow_up_pids:
            continue
        if category == "recent" and not completed_visits:
            continue
        if search:
            q = search.strip().lower()
            if q not in item["full_name"].lower() and q not in item["patient_id"].lower() and q not in item["patient_code"].lower():
                continue
        result.append(item)
    return result


def get_doctor_patient_profile(user: dict, patient_id: str) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    summary_list = [p for p in list_doctor_patients(user) if p["patient_id"] == patient_id]
    if not summary_list:
        raise HTTPException(403, "Patient is not assigned to this doctor")
    summary = summary_list[0]
    has_consent = _doctor_has_patient_consent(user, patient_id, "read_passport")

    passport = get_passport_records(patient_id, limit=50) if has_consent else None
    reports = clean(_db().documents.find({"patient": patient_id}, {"_id": 0, "pages": 0, "original_pdf": 0}).sort("uploaded_at", -1).limit(50)) if has_consent else []
    consultations = clean(_db().consultations.find({"patient_id": patient_id, "doctor_id": {"$in": doc_ids}}, {"_id": 0}).sort("created_at", -1).limit(50))
    prescriptions = clean(_db().prescriptions.find({"patient_id": patient_id, "doctor_id": {"$in": doc_ids}}, {"_id": 0}).sort("created_at", -1).limit(50))
    appointments = clean(_db().appointment_slots.find({"patient_id": patient_id, "doctor_id": {"$in": doc_ids}, "status": {"$ne": "available"}}, {"_id": 0, "consultation_note": 0}).sort("scheduled_at", -1).limit(50))
    follow_ups = clean(_db().follow_ups.find({"patient_id": patient_id, "doctor_id": {"$in": doc_ids}}, {"_id": 0}).sort("follow_up_date", -1).limit(50))

    return {
        "patient": summary,
        "has_consent": has_consent,
        "passport": passport,
        "reports": reports,
        "consultations": consultations,
        "prescriptions": prescriptions,
        "appointments": appointments,
        "follow_ups": follow_ups,
    }


def get_patient_timeline(user: dict, patient_id: str) -> list[dict]:
    profile = get_doctor_patient_profile(user, patient_id)
    events: list[dict] = []
    for a in profile["appointments"]:
        events.append({"type": "appointment", "date": a.get("scheduled_at", ""), "title": f"Appointment ({a.get('department', 'OPD')})", "status": a.get("status", "")})
    for c in profile["consultations"]:
        events.append({"type": "consultation", "date": c.get("finalised_at") or c.get("created_at", ""), "title": c.get("chief_complaint") or "Clinical Consultation", "status": c.get("status", "")})
    for rx in profile["prescriptions"]:
        events.append({"type": "prescription", "date": rx.get("finalised_at") or rx.get("created_at", ""), "title": f"Prescription ({len(rx.get('medicines', []))} medicine(s))", "status": rx.get("status", "")})
    for r in profile["reports"]:
        events.append({"type": "report", "date": r.get("uploaded_at", ""), "title": f"Report: {r.get('name', 'PDF')}", "status": r.get("review_status") or ("reviewed" if r.get("labs_verified") else "pending_review")})
    for fu in profile["follow_ups"]:
        events.append({"type": "follow_up", "date": fu.get("follow_up_date", ""), "title": f"Follow-up: {fu.get('reason', '')}", "status": fu.get("status", "")})
    return sorted(events, key=lambda e: str(e.get("date", "")), reverse=True)


# ---------------------------------------------------------------------------
# 5. Medical Reports Review & Comments
# ---------------------------------------------------------------------------

def get_patient_reports(user: dict, patient_id: str) -> list[dict]:
    assert_patient_access(_db(), user, patient_id, "list_documents")
    rows = clean(_db().documents.find({"patient": patient_id}, {"_id": 0, "pages": 0, "original_pdf": 0}).sort("uploaded_at", -1).limit(100))
    for r in rows:
        r.setdefault("review_status", "reviewed" if r.get("labs_verified") else "pending_review")
        r.setdefault("comments", [])
    return rows


def get_report_detail(user: dict, report_id: str) -> dict:
    doc = _db().documents.find_one({"id": report_id}, {"_id": 0, "original_pdf": 0})
    if not doc:
        raise HTTPException(404, "Medical report not found")
    assert_patient_access(_db(), user, doc["patient"], "read_passport")
    doc.setdefault("review_status", "reviewed" if doc.get("labs_verified") else "pending_review")
    doc.setdefault("comments", [])
    return doc


def get_report_binary(user: dict, report_id: str) -> tuple[bytes, str, str]:
    doc = _db().documents.find_one({"id": report_id}, {"patient": 1, "name": 1, "original_pdf": 1, "content_type": 1})
    if not doc or not doc.get("original_pdf"):
        raise HTTPException(404, "Original PDF unavailable")
    assert_patient_access(_db(), user, doc["patient"], "view_original")
    return bytes(doc["original_pdf"]), doc.get("name") or f"report_{report_id}.pdf", doc.get("content_type") or "application/pdf"


def upload_patient_document(
    user: dict,
    patient_id: str,
    filename: str,
    raw_bytes: bytes,
    category: str = "Doctor-Uploaded Documents",
    report_date: str = "",
    hospital_name: str = "",
    description: str = "",
) -> dict:
    assert_patient_access(_db(), user, patient_id, "read_passport")
    _, profile = _doctor_identity_set(user)
    from backend.app.modules.patients.portal_service import ingest_shared_medical_document

    doctor_name = (profile or {}).get("full_name") or user.get("email", "Doctor")
    return ingest_shared_medical_document(
        pid=patient_id,
        filename=filename,
        raw_bytes=raw_bytes,
        category=category,
        uploaded_by_role="doctor",
        uploaded_by_uid=user["sub"],
        uploaded_by_name=doctor_name,
        report_date=report_date,
        hospital_name=hospital_name,
        description=description,
        hospital_id=(profile or {}).get("hospital_id"),
    )


def update_report_review(user: dict, report_id: str, review_status: str, comment: str = "") -> dict:
    doc = _db().documents.find_one({"id": report_id})
    if not doc:
        raise HTTPException(404, "Report not found")
    assert_patient_access(_db(), user, doc["patient"], "verify_labs")
    valid = {"new", "ai_analysed", "pending_review", "reviewed", "follow_up_required"}
    if review_status not in valid:
        raise HTTPException(422, "Invalid review_status")
    labs_verified = review_status == "reviewed"
    labs = doc.get("extracted_labs", [])
    for lab in labs:
        lab["verified"] = labs_verified
    update_doc: dict[str, Any] = {
        "$set": {
            "review_status": review_status,
            "labs_verified": labs_verified,
            "extracted_labs": labs,
            "reviewed_by": user["sub"],
            "reviewed_at": _now(),
        }
    }
    if comment.strip():
        update_doc["$push"] = {
            "comments": {
                "id": uuid.uuid4().hex,
                "doctor_uid": user["sub"],
                "doctor_email": user["email"],
                "text": comment.strip(),
                "created_at": _now(),
            }
        }
    updated = _db().documents.find_one_and_update({"id": report_id}, update_doc, return_document=ReturnDocument.AFTER)
    log_audit(_db(), user, "doctor_review_report", "document", report_id, details=review_status)
    return {k: v for k, v in updated.items() if k not in {"_id", "original_pdf", "pages"}}


# ---------------------------------------------------------------------------
# 6. AI Health Assistant (Strictly Grounded & Consent-Gated)
# ---------------------------------------------------------------------------

def _record_ai_interaction(user: dict, patient_id: str, mode: str, prompt: str, response_payload: dict) -> None:
    aid = uuid.uuid4().hex
    _db().ai_interactions.insert_one({
        "_id": aid,
        "id": aid,
        "doctor_uid": user["sub"],
        "patient_id": patient_id,
        "mode": mode,
        "prompt": prompt[:500],
        "response": response_payload,
        "created_at": _now(),
    })


def generate_ai_patient_summary(user: dict, patient_id: str) -> dict:
    assert_patient_access(_db(), user, patient_id, "summarize_document")
    passport = get_passport_records(patient_id, limit=30)
    docs = clean(_db().documents.find({"patient": patient_id}, {"_id": 0, "original_pdf": 0, "pages": 0}).sort("uploaded_at", -1).limit(10))
    doc_ids, _ = _doctor_identity_set(user)
    consults = clean(_db().consultations.find({"patient_id": patient_id, "doctor_id": {"$in": doc_ids}, "status": "FINALISED"}, {"_id": 0}).sort("finalised_at", -1).limit(5))

    conditions = [c.get("DESCRIPTION") for c in passport.get("conditions", []) if c.get("DESCRIPTION")]
    meds = [m.get("DESCRIPTION") for m in passport.get("medications", []) if m.get("DESCRIPTION")]
    obs = passport.get("observations", [])[:8]
    missing = []
    if not conditions:
        missing.append("No formal medical conditions documented in Health Passport.")
    if not docs:
        missing.append("No uploaded laboratory PDFs available.")
    if not obs:
        missing.append("No longitudinal vital/lab observations recorded.")

    result = {
        "patientId": patient_id,
        "summary": (
            f"Summary compiled from {len(obs)} recorded observations, {len(conditions)} documented conditions, "
            f"{len(meds)} medication entries, {len(docs)} uploaded reports, and {len(consults)} prior consultations."
        ),
        "conditions": conditions[:10],
        "medications": meds[:10],
        "recentObservations": [
            {"label": o.get("DESCRIPTION"), "value": o.get("VALUE"), "units": o.get("UNITS"), "date": o.get("DATE")}
            for o in obs
        ],
        "recentReports": [{"id": d["id"], "name": d.get("name"), "uploadedAt": d.get("uploaded_at")} for d in docs[:5]],
        "recentConsultations": [
            {"id": c["id"], "date": c.get("finalised_at"), "diagnosis": c.get("diagnosis", []), "chiefComplaint": c.get("chief_complaint")}
            for c in consults
        ],
        "missingInformation": missing,
        "sources": [*[d["id"] for d in docs[:5]], *[c["id"] for c in consults]],
        "requiresDoctorReview": True,
        "disclaimer": "AI summary is decision support derived strictly from authorized HealthVerse records. Clinician review required.",
    }
    _record_ai_interaction(user, patient_id, "patient_summary", "Generate patient AI summary", result)
    return result


def ask_ai_about_patient(user: dict, patient_id: str, question: str, report_ids: list[str] | None = None) -> dict:
    assert_patient_access(_db(), user, patient_id, "query_rag")
    q = {"patient": patient_id}
    if report_ids:
        q["id"] = {"$in": report_ids}
    docs = list(_db().documents.find(q, {"_id": 0, "original_pdf": 0}).sort("uploaded_at", -1).limit(5))
    passport = get_passport_records(patient_id, limit=25)

    rag_answer = {"answer": "", "abstained": True, "citations": []}
    if docs:
        rag_answer = grounded_qa(docs, question)

    # Supplement strictly with verified Passport structured facts when helpful
    passport_facts = []
    for cond in passport.get("conditions", [])[:5]:
        passport_facts.append(f"Condition: {cond.get('DESCRIPTION')}")
    for obs in passport.get("observations", [])[:5]:
        passport_facts.append(f"{obs.get('DESCRIPTION')}: {obs.get('VALUE')} {obs.get('UNITS', '')} ({str(obs.get('DATE', ''))[:10]})")

    if rag_answer.get("abstained") and passport_facts:
        summary_text = "No matching phrasing in uploaded PDFs; structured Health Passport records show: " + "; ".join(passport_facts)
    elif rag_answer.get("abstained"):
        summary_text = "Insufficient information found in the patient's authorized reports and Health Passport to answer this question."
    else:
        summary_text = rag_answer.get("answer", "")

    payload = {
        "answer": summary_text,
        "citations": rag_answer.get("citations", []),
        "sources": [d["id"] for d in docs],
        "abstained": rag_answer.get("abstained", False) and not bool(passport_facts),
        "requiresDoctorReview": True,
        "disclaimer": "Grounded decision-support response only. Verify against source PDF reports before clinical decisions.",
    }
    _record_ai_interaction(user, patient_id, "ask_ai", question, payload)
    return payload


def analyse_or_compare_reports(user: dict, patient_id: str, report_ids: list[str]) -> dict:
    assert_patient_access(_db(), user, patient_id, "summarize_document")
    if not report_ids:
        raise HTTPException(422, "Select at least one report to analyse")
    docs = list(_db().documents.find({"patient": patient_id, "id": {"$in": report_ids}}, {"_id": 0, "original_pdf": 0}).sort("uploaded_at", 1))
    if not docs:
        raise HTTPException(404, "No matching reports found for this patient")

    if len(docs) == 1:
        doc = docs[0]
        summary = summarize_document(doc, language="en")
        _db().documents.update_one({"id": doc["id"], "review_status": {"$in": [None, "new"]}}, {"$set": {"review_status": "ai_analysed"}})
        payload = {
            "reportId": doc["id"],
            "name": doc.get("name"),
            "uploadedAt": doc.get("uploaded_at"),
            "summary": summary.get("summary_en", ""),
            "extractedLabs": doc.get("extracted_labs", []),
            "missingInformation": [] if doc.get("extracted_labs") else ["No structured numeric lab parameters detected; inspect PDF viewer directly."],
            "requiresDoctorReview": True,
            "sources": [doc["id"]],
        }
        _record_ai_interaction(user, patient_id, "analyse_report", f"Analyse {doc['id']}", payload)
        return payload

    # Multi-report numeric comparison across dates
    prev_doc, latest_doc = docs[0], docs[-1]
    prev_map = {str(l.get("label", "")).lower(): l for l in prev_doc.get("extracted_labs", [])}
    latest_map = {str(l.get("label", "")).lower(): l for l in latest_doc.get("extracted_labs", [])}
    comparisons = []
    for key in sorted(set([*prev_map.keys(), *latest_map.keys()])):
        p_lab = prev_map.get(key)
        l_lab = latest_map.get(key)
        p_val = p_lab.get("value") if p_lab else None
        l_val = l_lab.get("value") if l_lab else None
        obs_text = "Only present in one report."
        if p_val is not None and l_val is not None:
            try:
                diff = round(float(l_val) - float(p_val), 2)
                obs_text = "Unchanged" if diff == 0 else (f"Increased by +{diff}" if diff > 0 else f"Decreased by {diff}")
            except (TypeError, ValueError):
                obs_text = "Value format non-numeric; compare directly."
        comparisons.append({
            "field": (l_lab or p_lab or {}).get("label", key),
            "unit": (l_lab or p_lab or {}).get("unit", ""),
            "previousValue": p_val,
            "latestValue": l_val,
            "observation": obs_text,
        })

    payload = {
        "summary": f"Compared {prev_doc.get('name')} ({str(prev_doc.get('uploaded_at', ''))[:10]}) against {latest_doc.get('name')} ({str(latest_doc.get('uploaded_at', ''))[:10]}).",
        "observations": comparisons,
        "missingInformation": [] if comparisons else ["No matching numeric parameters found across selected reports."],
        "requiresDoctorReview": True,
        "sources": [d["id"] for d in docs],
    }
    _record_ai_interaction(user, patient_id, "compare_reports", f"Compare {len(docs)} reports", payload)
    return payload


def get_health_trends(user: dict, patient_id: str) -> dict:
    assert_patient_access(_db(), user, patient_id, "read_twin_history")
    passport = get_passport_records(patient_id, limit=120)
    buckets: dict[str, list[dict[str, Any]]] = {"glucose": [], "blood_pressure": [], "cholesterol": [], "weight": []}
    for obs in passport.get("observations", []):
        desc = str(obs.get("DESCRIPTION", "")).lower()
        val = obs.get("VALUE")
        try:
            num = float(val)
        except (TypeError, ValueError):
            continue
        point = {"date": str(obs.get("DATE", ""))[:10], "value": num, "unit": obs.get("UNITS", ""), "label": obs.get("DESCRIPTION")}
        if "glucose" in desc or "hba1c" in desc or "sugar" in desc:
            buckets["glucose"].append(point)
        elif "systolic" in desc or "blood pressure" in desc or "diastolic" in desc:
            buckets["blood_pressure"].append(point)
        elif "cholesterol" in desc or "ldl" in desc or "hdl" in desc or "triglyceride" in desc:
            buckets["cholesterol"].append(point)
        elif "weight" in desc or "bmi" in desc:
            buckets["weight"].append(point)
    for k in buckets:
        buckets[k] = sorted(buckets[k], key=lambda p: p["date"])[-15:]
    return {"patientId": patient_id, "trends": buckets}


def get_ai_risk_insights(user: dict, patient_id: str) -> dict:
    assert_patient_access(_db(), user, patient_id, "read_twin")
    twin = get_or_update_twin(patient_id)
    payload = {
        "patientId": patient_id,
        "risks": twin.get("risks", {}),
        "requiresDoctorReview": True,
        "disclaimer": "Experimental calibrated risk decision support. Never substitutes physician clinical judgement.",
    }
    _record_ai_interaction(user, patient_id, "risk_insights", "Evaluate HealthTwin risks", payload)
    return payload


def list_ai_history(user: dict, patient_id: str) -> list[dict]:
    assert_patient_access(_db(), user, patient_id, "read_passport")
    return clean(_db().ai_interactions.find({"doctor_uid": user["sub"], "patient_id": patient_id}, {"_id": 0}).sort("created_at", -1).limit(30))


# ---------------------------------------------------------------------------
# 7. Live Queue Management (Shared with Admin & Patient Portals)
# ---------------------------------------------------------------------------

def get_doctor_queue(user: dict, *, hospital_id: str | None = None, history: bool = False) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    allowed_hids, active_hid = _doctor_hospital_ids(user, profile, hospital_id)
    q: dict[str, Any] = {}
    if active_hid:
        q["hospital_id"] = active_hid
    elif allowed_hids:
        q["hospital_id"] = {"$in": allowed_hids}
    if not history:
        q["status"] = {"$in": ["waiting", "called", "in_consultation", "completed", "skipped", "no_show"]}

    all_entries = clean(_db().queue_entries.find(q, {"_id": 0}).sort([("priority_rank", 1), ("created_at", 1)]).limit(200))
    doc_dept = (profile or {}).get("department_name")
    entries = [
        e for e in all_entries
        if not e.get("doctor_id") or e.get("doctor_id") in doc_ids or (doc_dept and e.get("department") == doc_dept)
    ]
    waiting = [e for e in entries if e.get("status") == "waiting"]
    current = next((e for e in entries if e.get("status") in {"called", "in_consultation"}), None)
    return {
        "current": current,
        "next": waiting[0] if waiting else None,
        "waiting_count": len(waiting),
        "emergency_count": sum(1 for e in waiting if e.get("acuity") == "emergency"),
        "completed_count": sum(1 for e in entries if e.get("status") == "completed"),
        "avg_wait_min": round(sum(e.get("estimated_wait_min", 10) for e in waiting) / len(waiting), 1) if waiting else 0.0,
        "entries": entries,
    }


def transition_doctor_queue(user: dict, queue_id: str, action: str, reason: str = "") -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    allowed_hids, _ = _doctor_hospital_ids(user, profile)
    entry = _db().queue_entries.find_one({"$or": [{"_id": queue_id}, {"token": queue_id}]})
    if not entry:
        raise HTTPException(404, "Queue entry not found")
    if allowed_hids and entry.get("hospital_id") not in allowed_hids:
        raise HTTPException(403, "Queue entry belongs to another hospital")

    status_map = {
        "call": ("called", "called_at"),
        "start": ("in_consultation", "started_at"),
        "complete": ("completed", "completed_at"),
        "skip": ("skipped", "skipped_at"),
        "no-show": ("no_show", "no_show_at"),
    }
    if action not in status_map:
        raise HTTPException(422, "Unsupported queue transition")
    new_status, stamp = status_map[action]
    updated = _db().queue_entries.find_one_and_update(
        {"_id": entry["_id"]},
        {"$set": {
            "status": new_status,
            stamp: _now(),
            "doctor_id": entry.get("doctor_id") or user["sub"],
            "doctor_name": entry.get("doctor_name") or (profile or {}).get("full_name") or user["email"],
            "skip_reason": reason.strip() if reason else entry.get("skip_reason", ""),
            "updated_at": _now(),
        }},
        return_document=ReturnDocument.AFTER,
    )
    # Synchronize linked appointment slot status cleanly!
    if entry.get("appointment_id"):
        appt_status_map = {"start": "in_consultation", "complete": "completed", "no-show": "no_show"}
        if action in appt_status_map:
            _db().appointment_slots.update_one(
                {"_id": entry["appointment_id"]},
                {"$set": {"status": appt_status_map[action], stamp: _now(), "updated_at": _now()}},
            )
    log_audit(_db(), user, f"doctor_queue_{action}", "queue_entry", entry["token"], details=reason)
    updated.pop("_id", None)
    return updated


# ---------------------------------------------------------------------------
# 8. Consultations (Draft -> Finalise -> Immutable Addendum)
# ---------------------------------------------------------------------------

def create_consultation(user: dict, data: dict[str, Any]) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    patient_id = data["patientId"].strip()
    appt_id = (data.get("appointmentId") or "").strip()
    hospital_id = data.get("hospitalId") or user.get("hospital_id") or (profile or {}).get("hospital_id")

    if appt_id:
        appt = _db().appointment_slots.find_one({"_id": appt_id, "doctor_id": {"$in": doc_ids}})
        if not appt:
            raise HTTPException(404, "Linked appointment not found for this doctor")
        hospital_id = appt.get("hospital_id") or hospital_id
        _db().appointment_slots.update_one({"_id": appt_id}, {"$set": {"status": "in_consultation", "service_started_at": _now()}})
        _db().queue_entries.update_one({"appointment_id": appt_id}, {"$set": {"status": "in_consultation", "started_at": _now()}})
    elif patient_id not in _accessible_patient_ids(user):
        raise HTTPException(403, "Patient is not assigned to this doctor")

    cid = uuid.uuid4().hex
    doc = {
        "_id": cid,
        "id": cid,
        "patient_id": patient_id,
        "doctor_id": user["sub"],
        "doctor_ids": doc_ids,
        "doctor_name": (profile or {}).get("full_name") or user["email"],
        "hospital_id": hospital_id,
        "appointment_id": appt_id,
        "chief_complaint": (data.get("chiefComplaint") or "").strip(),
        "symptoms": data.get("symptoms") or [],
        "vitals": data.get("vitals") or {},
        "examination": (data.get("examination") or "").strip(),
        "diagnosis": data.get("diagnosis") or [],
        "treatment_plan": (data.get("treatmentPlan") or "").strip(),
        "notes": (data.get("notes") or "").strip(),
        "addendums": [],
        "status": "DRAFT",
        "created_at": _now(),
        "updated_at": _now(),
        "finalised_at": None,
    }
    _db().consultations.insert_one(doc)
    log_audit(_db(), user, "create_consultation", "consultation", cid, details=f"patient={patient_id}")
    doc.pop("_id", None)
    return doc


def list_consultations(user: dict, patient_id: str | None = None, status: str | None = None) -> list[dict]:
    doc_ids, _ = _doctor_identity_set(user)
    q: dict[str, Any] = {"doctor_id": {"$in": doc_ids}}
    if patient_id:
        q["patient_id"] = patient_id
    if status and status != "all":
        q["status"] = status.upper()
    return clean(_db().consultations.find(q, {"_id": 0}).sort("created_at", -1).limit(200))


def get_consultation(user: dict, consultation_id: str) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    doc = _db().consultations.find_one({"_id": consultation_id, "doctor_id": {"$in": doc_ids}}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Consultation not found")
    return doc


def update_consultation_draft(user: dict, consultation_id: str, data: dict[str, Any]) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    existing = _db().consultations.find_one({"_id": consultation_id, "doctor_id": {"$in": doc_ids}})
    if not existing:
        raise HTTPException(404, "Consultation not found")
    if existing.get("status") == "FINALISED":
        raise HTTPException(409, "Finalised consultations cannot be overwritten; record an addendum instead")

    mapping = {
        "chiefComplaint": "chief_complaint",
        "symptoms": "symptoms",
        "vitals": "vitals",
        "examination": "examination",
        "diagnosis": "diagnosis",
        "treatmentPlan": "treatment_plan",
        "notes": "notes",
    }
    updates = {"updated_at": _now()}
    for camel, snake in mapping.items():
        if data.get(camel) is not None:
            updates[snake] = data[camel]
        elif data.get(snake) is not None:
            updates[snake] = data[snake]

    updated = _db().consultations.find_one_and_update({"_id": consultation_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    updated.pop("_id", None)
    return updated


def finalise_consultation(user: dict, consultation_id: str) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    existing = _db().consultations.find_one({"_id": consultation_id, "doctor_id": {"$in": doc_ids}})
    if not existing:
        raise HTTPException(404, "Consultation not found")
    if existing.get("status") == "FINALISED":
        existing.pop("_id", None)
        return existing

    stamp = _now()
    updated = _db().consultations.find_one_and_update(
        {"_id": consultation_id},
        {"$set": {"status": "FINALISED", "finalised_at": stamp, "updated_at": stamp}},
        return_document=ReturnDocument.AFTER,
    )
    summary_note = (
        f"Diagnosis: {', '.join(updated.get('diagnosis') or ['Clinical review'])}. "
        f"Plan: {updated.get('treatment_plan') or updated.get('notes') or 'See Doctor Consultation'}."
    ).strip()

    if updated.get("appointment_id"):
        _db().appointment_slots.update_one(
            {"_id": updated["appointment_id"]},
            {"$set": {"status": "completed", "service_completed_at": stamp, "consultation_note": summary_note}},
        )
        _db().queue_entries.update_one({"appointment_id": updated["appointment_id"]}, {"$set": {"status": "completed", "completed_at": stamp}})

    log_audit(_db(), user, "finalise_consultation", "consultation", consultation_id, details=f"patient={updated['patient_id']}")
    updated.pop("_id", None)
    return updated


def add_consultation_addendum(user: dict, consultation_id: str, note: str, reason: str = "") -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    existing = _db().consultations.find_one({"_id": consultation_id, "doctor_id": {"$in": doc_ids}})
    if not existing:
        raise HTTPException(404, "Consultation not found")
    entry = {"id": uuid.uuid4().hex, "doctor_uid": user["sub"], "note": note.strip(), "reason": reason.strip(), "created_at": _now()}
    updated = _db().consultations.find_one_and_update(
        {"_id": consultation_id},
        {"$push": {"addendums": entry}, "$set": {"status": "AMENDED", "updated_at": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    log_audit(_db(), user, "add_consultation_addendum", "consultation", consultation_id)
    updated.pop("_id", None)
    return updated


# ---------------------------------------------------------------------------
# 9. Prescriptions & Official PDF Generation
# ---------------------------------------------------------------------------

def create_prescription(user: dict, data: dict[str, Any]) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    patient_id = data["patientId"].strip()
    if patient_id not in _accessible_patient_ids(user):
        raise HTTPException(403, "Patient is not assigned to this doctor")

    rx_id = f"RX-{uuid.uuid4().hex[:8].upper()}"
    doc = {
        "_id": rx_id,
        "id": rx_id,
        "patient_id": patient_id,
        "patient_name": (data.get("patientName") or "").strip(),
        "consultation_id": (data.get("consultationId") or "").strip(),
        "doctor_id": user["sub"],
        "doctor_ids": doc_ids,
        "doctor_name": (profile or {}).get("full_name") or user["email"],
        "doctor_qualification": (profile or {}).get("qualification", ""),
        "doctor_license": (profile or {}).get("license_number", ""),
        "hospital_id": data.get("hospitalId") or user.get("hospital_id") or (profile or {}).get("hospital_id"),
        "medicines": data.get("medicines") or [],
        "notes": (data.get("notes") or "").strip(),
        "status": "DRAFT",
        "created_at": _now(),
        "updated_at": _now(),
        "finalised_at": None,
    }
    _db().prescriptions.insert_one(doc)
    log_audit(_db(), user, "create_prescription", "prescription", rx_id, details=f"patient={patient_id}")
    doc.pop("_id", None)
    return doc


def list_prescriptions(user: dict, patient_id: str | None = None, status: str | None = None) -> list[dict]:
    doc_ids, _ = _doctor_identity_set(user)
    q: dict[str, Any] = {"doctor_id": {"$in": doc_ids}}
    if patient_id:
        q["patient_id"] = patient_id
    if status and status != "all":
        q["status"] = status.upper()
    return clean(_db().prescriptions.find(q, {"_id": 0}).sort("created_at", -1).limit(200))


def update_prescription_draft(user: dict, rx_id: str, data: dict[str, Any]) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    existing = _db().prescriptions.find_one({"_id": rx_id, "doctor_id": {"$in": doc_ids}})
    if not existing:
        raise HTTPException(404, "Prescription not found")
    if existing.get("status") != "DRAFT":
        raise HTTPException(409, "Only draft prescriptions can be edited")
    updates = {"updated_at": _now()}
    if data.get("medicines") is not None:
        updates["medicines"] = data["medicines"]
    if data.get("notes") is not None:
        updates["notes"] = data["notes"]
    updated = _db().prescriptions.find_one_and_update({"_id": rx_id}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    updated.pop("_id", None)
    return updated


def finalise_prescription(user: dict, rx_id: str) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    existing = _db().prescriptions.find_one({"_id": rx_id, "doctor_id": {"$in": doc_ids}})
    if not existing:
        raise HTTPException(404, "Prescription not found")
    if not existing.get("medicines"):
        raise HTTPException(422, "Add at least one medicine before finalising a prescription")

    stamp = _now()
    updated = _db().prescriptions.find_one_and_update(
        {"_id": rx_id},
        {"$set": {"status": "ACTIVE", "finalised_at": stamp, "updated_at": stamp}},
        return_document=ReturnDocument.AFTER,
    )
    # Automatically publish finalised medicines to Patient's Health Passport (`db.medications`)
    for idx, med in enumerate(updated.get("medicines", [])):
        med_desc = f"{med.get('name', 'Medicine')} {med.get('dosage', '')} ({med.get('frequency', '')}, {med.get('duration', '')})".strip()
        _db().medications.update_one(
            {"_id": f"{rx_id}:{idx}"},
            {"$set": {
                "PATIENT": updated["patient_id"],
                "DESCRIPTION": med_desc,
                "DOSAGE": med.get("dosage", ""),
                "FREQUENCY": med.get("frequency", ""),
                "DURATION": med.get("duration", ""),
                "ROUTE": med.get("route", "Oral"),
                "INSTRUCTIONS": med.get("instructions", ""),
                "START": stamp[:10],
                "PRESCRIPTION_ID": rx_id,
                "PRESCRIBED_BY": updated.get("doctor_name", ""),
                "STATUS": "ACTIVE",
            }},
            upsert=True,
        )
    log_audit(_db(), user, "finalise_prescription", "prescription", rx_id, details=f"patient={updated['patient_id']}")
    updated.pop("_id", None)
    return updated


def discontinue_prescription(user: dict, rx_id: str, reason: str = "") -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    updated = _db().prescriptions.find_one_and_update(
        {"_id": rx_id, "doctor_id": {"$in": doc_ids}},
        {"$set": {"status": "DISCONTINUED", "discontinue_reason": reason.strip(), "updated_at": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(404, "Prescription not found")
    _db().medications.update_many({"PRESCRIPTION_ID": rx_id}, {"$set": {"STATUS": "DISCONTINUED", "STOP": _today_prefix()}})
    log_audit(_db(), user, "discontinue_prescription", "prescription", rx_id, details=reason)
    updated.pop("_id", None)
    return updated


def render_prescription_pdf(user: dict, rx_id: str) -> bytes:
    doc_ids, _ = _doctor_identity_set(user)
    rx = _db().prescriptions.find_one({"_id": rx_id, "doctor_id": {"$in": doc_ids}})
    if not rx:
        raise HTTPException(404, "Prescription not found")
    hospital = _db().hospitals.find_one({"_id": rx.get("hospital_id")}) if rx.get("hospital_id") else None

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "HealthVerse AI - Clinical Prescription", ln=True)
    pdf.set_font("Helvetica", size=10)
    pdf.cell(0, 6, f"Hospital: {(hospital or {}).get('name', 'HealthVerse Partner Hospital')} | Date: {str(rx.get('finalised_at') or rx.get('created_at', ''))[:10]}", ln=True)
    pdf.cell(0, 6, f"Prescription ID: {rx['id']} | Status: {rx.get('status', 'ACTIVE')}", ln=True)
    pdf.cell(0, 6, f"Prescribing Physician: {rx.get('doctor_name', '')} ({rx.get('doctor_qualification', '')}) | Reg: {rx.get('doctor_license') or 'Verified'}", ln=True)
    pdf.cell(0, 6, f"Patient ID: {rx['patient_id']} | Patient Name: {rx.get('patient_name') or 'Registered Patient'}", ln=True)
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Prescribed Medications:", ln=True)
    pdf.set_font("Helvetica", size=10)
    for idx, med in enumerate(rx.get("medicines", []), start=1):
        line = f"{idx}. {med.get('name', '')} - {med.get('dosage', '')} | {med.get('frequency', '')} | {med.get('duration', '')} ({med.get('route', 'Oral')})"
        pdf.multi_cell(0, 6, line.encode("latin-1", "replace").decode("latin-1"))
        if med.get("instructions"):
            pdf.multi_cell(0, 5, f"   Instructions: {med['instructions']}".encode("latin-1", "replace").decode("latin-1"))
    if rx.get("notes"):
        pdf.ln(4)
        pdf.multi_cell(0, 6, f"Doctor Notes: {rx['notes']}".encode("latin-1", "replace").decode("latin-1"))
    pdf.ln(8)
    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(0, 6, "Generated by HealthVerse AI Clinical Decision Support. Authenticated Physician Record.", ln=True)
    out = pdf.output(dest="S")
    return out.encode("latin-1") if isinstance(out, str) else bytes(out)


# ---------------------------------------------------------------------------
# 10. Follow-up Management (Linked to Shared Appointment Slots)
# ---------------------------------------------------------------------------

def create_follow_up(user: dict, data: dict[str, Any]) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    patient_id = data["patientId"].strip()
    if patient_id not in _accessible_patient_ids(user):
        raise HTTPException(403, "Patient is not assigned to this doctor")

    fid = uuid.uuid4().hex
    follow_doc = {
        "_id": fid,
        "id": fid,
        "patient_id": patient_id,
        "patient_name": (data.get("patientName") or "").strip(),
        "doctor_id": user["sub"],
        "doctor_ids": doc_ids,
        "doctor_name": (profile or {}).get("full_name") or user["email"],
        "hospital_id": data.get("hospitalId") or user.get("hospital_id") or (profile or {}).get("hospital_id"),
        "consultation_id": (data.get("consultationId") or "").strip(),
        "follow_up_date": data["followUpDate"].strip(),
        "reason": data.get("reason", "Clinical follow-up").strip(),
        "instructions": data.get("instructions", "").strip(),
        "priority": data.get("priority", "normal").lower(),
        "appointment_type": data.get("appointmentType", "in-person").lower(),
        "linked_appointment_id": "",
        "status": "scheduled",
        "created_at": _now(),
        "updated_at": _now(),
    }
    _db().follow_ups.insert_one(follow_doc)
    log_audit(_db(), user, "create_follow_up", "follow_up", fid, details=follow_doc["follow_up_date"])
    follow_doc.pop("_id", None)
    return follow_doc


def list_follow_ups(user: dict, filter_kind: str = "all") -> list[dict]:
    doc_ids, _ = _doctor_identity_set(user)
    today = _today_prefix()
    q: dict[str, Any] = {"doctor_id": {"$in": doc_ids}}
    rows = clean(_db().follow_ups.find(q, {"_id": 0}).sort("follow_up_date", 1).limit(200))
    for r in rows:
        if r.get("status") in {"scheduled", "required"} and str(r.get("follow_up_date", "")) < today:
            r["is_overdue"] = True
        else:
            r["is_overdue"] = False

    if filter_kind == "upcoming":
        return [r for r in rows if r.get("status") in {"scheduled", "required"} and not r["is_overdue"]]
    if filter_kind == "overdue":
        return [r for r in rows if r["is_overdue"]]
    if filter_kind == "completed":
        return [r for r in rows if r.get("status") == "completed"]
    return rows


def update_follow_up(user: dict, follow_up_id: str, data: dict[str, Any]) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    updates = {k: v for k, v in data.items() if k in {"follow_up_date", "reason", "instructions", "priority", "status"} and v is not None}
    updates["updated_at"] = _now()
    updated = _db().follow_ups.find_one_and_update({"_id": follow_up_id, "doctor_id": {"$in": doc_ids}}, {"$set": updates}, return_document=ReturnDocument.AFTER)
    if not updated:
        raise HTTPException(404, "Follow-up not found")
    updated.pop("_id", None)
    return updated


def create_linked_follow_up_appointment(user: dict, follow_up_id: str, scheduled_at: str) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    fu = _db().follow_ups.find_one({"_id": follow_up_id, "doctor_id": {"$in": doc_ids}})
    if not fu:
        raise HTTPException(404, "Follow-up not found")
    hid = fu.get("hospital_id") or user.get("hospital_id") or (profile or {}).get("hospital_id")
    if not hid:
        raise HTTPException(422, "Hospital association required to book follow-up slot")

    slot_id = f"{user['sub']}:{scheduled_at.strip()}"
    if _db().appointment_slots.find_one({"_id": slot_id, "status": {"$in": ["booked", "confirmed", "checked_in", "in_consultation"]}}):
        raise HTTPException(409, "You already have an appointment booked at this time")
    ref = f"FU-{uuid.uuid4().hex[:8].upper()}"
    slot = {
        "_id": slot_id,
        "id": slot_id,
        "hospital_id": hid,
        "doctor_id": user["sub"],
        "doctor_name": (profile or {}).get("full_name") or user["email"],
        "department": (profile or {}).get("department_name", "General"),
        "scheduled_at": scheduled_at.strip(),
        "patient_id": fu["patient_id"],
        "patient_name": fu.get("patient_name") or "Follow-up Patient",
        "reason": f"Follow-up: {fu.get('reason', '')}",
        "appointment_type": fu.get("appointment_type", "in-person"),
        "status": "booked",
        "reference": ref,
        "booked_at": _now(),
    }
    _db().appointment_slots.replace_one({"_id": slot_id}, slot, upsert=True)
    _db().follow_ups.update_one({"_id": follow_up_id}, {"$set": {"linked_appointment_id": slot_id, "follow_up_date": scheduled_at[:10], "status": "scheduled", "updated_at": _now()}})
    log_audit(_db(), user, "follow_up_appointment_created", "appointment_slot", slot_id, details=ref)
    return {k: v for k, v in slot.items() if k != "_id"}


# ---------------------------------------------------------------------------
# 11. Doctor Schedule, Availability & Leave Requests (Synced with Admin)
# ---------------------------------------------------------------------------

def get_doctor_schedule(user: dict) -> dict:
    doc_ids, _ = _doctor_identity_set(user)
    schedules = clean(_db().doctor_schedules.find({"doctor_id": {"$in": doc_ids}, "status": {"$ne": "cancelled"}}, {"_id": 0}).sort("day_of_week", 1))
    blocked = clean(_db().doctor_blocked_slots.find({"doctor_id": {"$in": doc_ids}}, {"_id": 0}).sort("date", 1))
    leaves = clean(_db().leave_requests.find({"doctor_id": {"$in": doc_ids}}, {"_id": 0}).sort("created_at", -1))
    return {"schedules": schedules, "blocked_slots": blocked, "leave_requests": leaves}


def upsert_working_hours(user: dict, data: dict[str, Any]) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    allowed_hids, active_hid = _doctor_hospital_ids(user, profile, data.get("hospital_id"))
    hid = active_hid or (allowed_hids[0] if allowed_hids else None)
    if not hid:
        raise HTTPException(422, "Assigned hospital required before saving working hours")
    day = data["day_of_week"].strip().lower()
    start_t = data["start_time"].strip()
    end_t = data["end_time"].strip()
    if end_t <= start_t:
        raise HTTPException(422, "End time must be after start time")

    # Prevent overlap across OTHER hospitals
    for row in _db().doctor_schedules.find({"doctor_id": {"$in": doc_ids}, "day_of_week": day, "hospital_id": {"$ne": hid}, "status": {"$in": ["active", "leave"]}}):
        if start_t < row["end_time"] and end_t > row["start_time"]:
            raise HTTPException(409, f"Working hours overlap with another hospital shift ({row['start_time']}-{row['end_time']})")

    sid = f"{user['sub']}:{hid}:{day}"
    doc = {
        "_id": sid,
        "id": sid,
        "doctor_id": user["sub"],
        "doctor_name": (profile or {}).get("full_name") or user["email"],
        "hospital_id": hid,
        "department_name": (profile or {}).get("department_name", "General"),
        "day_of_week": day,
        "start_time": start_t,
        "end_time": end_t,
        "slot_duration_min": int(data.get("slot_duration_min", 15)),
        "max_patients": int(data.get("max_patients", 20)),
        "room_number": data.get("room_number", ""),
        "status": "active",
        "updated_at": _now(),
    }
    _db().doctor_schedules.replace_one({"_id": sid}, doc, upsert=True)
    log_audit(_db(), user, "doctor_update_working_hours", "doctor_schedule", sid)
    doc.pop("_id", None)
    return doc


def block_doctor_slot(user: dict, data: dict[str, Any]) -> dict:
    _, profile = _doctor_identity_set(user)
    bid = uuid.uuid4().hex
    doc = {
        "_id": bid,
        "id": bid,
        "doctor_id": user["sub"],
        "hospital_id": data.get("hospital_id") or (profile or {}).get("hospital_id"),
        "date": data["date"].strip(),
        "start_time": data["start_time"].strip(),
        "end_time": data["end_time"].strip(),
        "reason": data.get("reason", "Unavailable").strip(),
        "created_at": _now(),
    }
    _db().doctor_blocked_slots.insert_one(doc)
    doc.pop("_id", None)
    return doc


def delete_blocked_slot(user: dict, block_id: str) -> dict:
    res = _db().doctor_blocked_slots.delete_one({"_id": block_id, "doctor_id": user["sub"]})
    if res.deleted_count == 0:
        raise HTTPException(404, "Blocked slot not found")
    return {"id": block_id, "deleted": True}


def submit_leave_request(user: dict, data: dict[str, Any]) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    allowed_hids, active_hid = _doctor_hospital_ids(user, profile, data.get("hospital_id"))
    hid = active_hid or (allowed_hids[0] if allowed_hids else None)
    lid = uuid.uuid4().hex
    doc = {
        "_id": lid,
        "id": lid,
        "doctor_id": user["sub"],
        "doctor_ids": doc_ids,
        "doctor_name": (profile or {}).get("full_name") or user["email"],
        "doctor_email": user["email"],
        "hospital_id": hid,
        "start_date": data["start_date"].strip(),
        "end_date": data["end_date"].strip(),
        "reason": data.get("reason", "").strip(),
        "status": "pending",
        "created_at": _now(),
    }
    _db().leave_requests.insert_one(doc)
    log_audit(_db(), user, "doctor_submit_leave", "leave_request", lid, details=f"{doc['start_date']}..{doc['end_date']}")
    doc.pop("_id", None)
    return doc


def cancel_leave_request(user: dict, leave_id: str) -> dict:
    res = _db().leave_requests.delete_one({"_id": leave_id, "doctor_id": user["sub"], "status": "pending"})
    if res.deleted_count == 0:
        raise HTTPException(404, "Pending leave request not found")
    return {"id": leave_id, "cancelled": True}


# ---------------------------------------------------------------------------
# 12. Notifications & Personal Clinical Analytics
# ---------------------------------------------------------------------------

def list_doctor_notifications(user: dict) -> dict:
    doc_ids, profile = _doctor_identity_set(user)
    rows = clean(_db().doctor_notifications.find({"doctor_uid": user["sub"]}, {"_id": 0}).sort("created_at", -1).limit(100))
    if not rows:
        # Synthesize helpful live operational items when empty without duplicating writes
        recent_appts = clean(_db().appointment_slots.find({"doctor_id": {"$in": doc_ids}, "status": "booked"}, {"_id": 0, "id": 1, "reference": 1, "department": 1, "scheduled_at": 1}).sort("booked_at", -1).limit(5))
        for a in recent_appts:
            rows.append({
                "id": f"appt-{a['id']}",
                "category": "appointment",
                "title": f"Appointment {a.get('reference', '')} booked",
                "message": f"{a.get('department', 'OPD')} scheduled for {a.get('scheduled_at', '')}",
                "read": False,
                "created_at": _now(),
            })
    return {
        "unread_count": sum(1 for r in rows if not r.get("read")),
        "notifications": rows,
    }


def mark_doctor_notification_read(user: dict, notif_id: str | None = None) -> dict:
    if notif_id:
        _db().doctor_notifications.update_one({"_id": notif_id, "doctor_uid": user["sub"]}, {"$set": {"read": True}})
    else:
        _db().doctor_notifications.update_many({"doctor_uid": user["sub"]}, {"$set": {"read": True}})
    return {"ok": True}


def get_doctor_analytics(user: dict, hospital_id: str | None = None) -> dict:
    scope = _appt_scope(user, hospital_id)
    doc_ids, _ = _doctor_identity_set(user)
    appts = clean(_db().appointment_slots.find(scope, {"_id": 0, "consultation_note": 0}).limit(500))
    status_counts: dict[str, int] = {}
    for a in appts:
        st = a.get("status", "unknown")
        status_counts[st] = status_counts.get(st, 0) + 1

    consults = clean(_db().consultations.find({"doctor_id": {"$in": doc_ids}}, {"_id": 0}).limit(500))
    prescriptions = _db().prescriptions.count_documents({"doctor_id": {"$in": doc_ids}})
    today = datetime.now(timezone.utc).date()
    days = [(today - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]
    trends = [
        {
            "date": d,
            "appointments": sum(1 for a in appts if str(a.get("scheduled_at", "")).startswith(d)),
            "consultations": sum(1 for c in consults if str(c.get("created_at", "")).startswith(d)),
        }
        for d in days
    ]

    return {
        "appointments": {
            "total": len(appts),
            "completed": status_counts.get("completed", 0),
            "cancelled": status_counts.get("cancelled", 0),
            "no_show": status_counts.get("no_show", 0),
            "by_status": status_counts,
        },
        "patients": {
            "total_assigned": len(_accessible_patient_ids(user)),
            "follow_ups_pending": _db().follow_ups.count_documents({"doctor_id": {"$in": doc_ids}, "status": {"$in": ["scheduled", "required"]}}),
        },
        "consultations": {
            "total": len(consults),
            "finalised": sum(1 for c in consults if c.get("status") in {"FINALISED", "AMENDED"}),
            "prescriptions_issued": prescriptions,
        },
        "trends": trends,
    }
