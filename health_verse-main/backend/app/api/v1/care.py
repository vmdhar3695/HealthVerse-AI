"""Partner hospitals, appointment slots, and organization-scoped visit updates."""
import asyncio
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator
from typing import Annotated
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.concurrency import run_in_threadpool

from backend.app.core.config import CORS_ORIGINS
from backend.app.core.database import db
from backend.app.core.security import authenticate_token, log_audit, require_user

router = APIRouter()


def now():
    return datetime.now(timezone.utc).isoformat()


def authorize(user, *roles):
    if user["role"] not in roles:
        raise HTTPException(403, "This action is unavailable for your workspace")


class PartnerInput(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    city: str = Field(min_length=2, max_length=120)
    directory_id: str = Field(default="", max_length=150)
    address: str = Field(default="", max_length=400)
    hospital_type: Literal["government", "private", "charitable", "other"] = "other"
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    departments: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]] = Field(default_factory=list, max_length=30)
    facilities: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude")
        return self




class ApplicationInput(PartnerInput):
    registration_number: str = Field(min_length=3, max_length=100)
    services: str = Field(min_length=3, max_length=1000)


class ApplicationDecision(BaseModel):
    status: Literal["approved", "rejected", "correction_requested"]
    message: str = Field(default="", max_length=1000)


class StaffInput(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    role: Literal["doctor", "admin"]
    hospital_id: str = Field(min_length=1, max_length=64)


class SlotInput(BaseModel):
    doctor_id: str = Field(min_length=1, max_length=128)
    department: str = Field(min_length=2, max_length=100)
    scheduled_at: AwareDatetime


class VisitInput(BaseModel):
    status: Literal["cancelled", "checked_in", "in_consultation", "completed", "no_show"]
    consultation_note: str = Field(default="", max_length=4000)


@router.get("/care/partners")
def partners():
    return list(db.hospitals.find({"active": True}, {"_id": 0}).sort("name").limit(500))


@router.post("/care/partners", status_code=201)
def add_partner(body: PartnerInput, user=Depends(require_user)):
    authorize(user, "super_admin")
    identifier = uuid.uuid4().hex
    partner = {"id": identifier, "active": True, **body.model_dump()}
    db.hospitals.insert_one({"_id": identifier, **partner})
    log_audit(db, user, "create_partner", "hospital", identifier)
    return partner


@router.post("/care/applications", status_code=201)
def apply(body: ApplicationInput, user=Depends(require_user)):
    authorize(user, "patient")
    identifier = uuid.uuid4().hex
    db.hospital_applications.insert_one({
        "_id": identifier, "id": identifier, "applicant_email": user["email"],
        "status": "submitted", "submitted_at": now(), **body.model_dump(),
    })
    return {"id": identifier, "status": "submitted"}


@router.get("/care/applications")
def applications(user=Depends(require_user)):
    authorize(user, "super_admin")
    return list(db.hospital_applications.find({}, {"_id": 0}).sort("submitted_at", -1).limit(100))


@router.patch("/care/applications/{identifier}")
def review_application(identifier: str, body: ApplicationDecision, user=Depends(require_user)):
    authorize(user, "super_admin")
    allowed = ["submitted", body.status]
    application = db.hospital_applications.find_one_and_update(
        {"_id": identifier, "status": {"$in": allowed}},
        {"$set": {"status": body.status, "review_message": body.message}},
        return_document=ReturnDocument.AFTER,
    )
    if not application:
        raise HTTPException(409, "This application was already reviewed")
    if body.status == "approved":
        db.hospitals.update_one({"_id": identifier}, {"$setOnInsert": {
            "id": identifier, "active": True, "name": application["name"],
            "city": application["city"], "directory_id": application["directory_id"],
        }}, upsert=True)
    log_audit(db, user, "review_application", "hospital_application", identifier, details=body.status)
    return {"id": identifier, "status": body.status}


@router.post("/care/staff", status_code=201)
def invite_staff(body: StaffInput, user=Depends(require_user)):
    authorize(user, "super_admin")
    email = body.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Enter a valid email")
    if not db.hospitals.find_one({"_id": body.hospital_id, "active": True}):
        raise HTTPException(404, "Partner hospital unavailable")
    if db.users.find_one({"email": email}):
        raise HTTPException(409, "Use an email without an existing workspace account")
    try:
        db.staff_invitations.insert_one({"_id": email, "role": body.role, "hospital_id": body.hospital_id})
    except DuplicateKeyError as exc:
        raise HTTPException(409, "An invitation already exists for this email") from exc
    log_audit(db, user, "provision_staff", "hospital", body.hospital_id)
    return {"status": "invited"}


def staff_hospital(user):
    hospital_id = user.get("hospital_id")
    if not hospital_id or not db.hospitals.find_one({"_id": hospital_id, "active": True}):
        raise HTTPException(403, "An active hospital membership is required")
    return hospital_id


@router.get("/care/doctors")
def doctors(user=Depends(require_user)):
    authorize(user, "admin")
    return list(db.users.find(
        {"hospital_id": staff_hospital(user), "role": "doctor", "disabled": {"$ne": True}},
        {"_id": 0, "id": 1, "full_name": 1, "email": 1},
    ).limit(200))


@router.post("/care/slots", status_code=201)
def create_slot(body: SlotInput, user=Depends(require_user)):
    authorize(user, "admin", "doctor")
    hospital_id = staff_hospital(user)
    scheduled = body.scheduled_at.astimezone(timezone.utc).isoformat()
    if scheduled <= now() or (user["role"] == "doctor" and body.doctor_id != user["sub"]):
        raise HTTPException(422, "Select a future time and an eligible doctor")
    doctor = db.users.find_one({
        "id": body.doctor_id, "hospital_id": hospital_id, "role": "doctor", "disabled": {"$ne": True},
    })
    if not doctor:
        raise HTTPException(404, "Doctor unavailable")
    identifier = f"{doctor['id']}:{scheduled}"
    slot = {
        "id": identifier, "hospital_id": hospital_id, "doctor_id": doctor["id"],
        "doctor_name": doctor.get("full_name") or doctor["email"],
        "department": body.department, "scheduled_at": scheduled, "status": "available",
    }
    try:
        db.appointment_slots.insert_one({"_id": identifier, **slot})
    except DuplicateKeyError as exc:
        raise HTTPException(409, "A slot already exists at this time") from exc
    return slot


@router.get("/care/slots/{hospital_id}")
def slots(hospital_id: str, user=Depends(require_user)):
    authorize(user, "patient")
    if not db.hospitals.find_one({"_id": hospital_id, "active": True}):
        raise HTTPException(404, "Partner hospital unavailable")
    active_doctors = db.users.distinct("id", {"hospital_id": hospital_id, "role": "doctor", "disabled": {"$ne": True}})
    return list(db.appointment_slots.find({
        "hospital_id": hospital_id, "doctor_id": {"$in": active_doctors},
        "scheduled_at": {"$gt": now()}, "status": "available",
    }, {"_id": 0}).sort("scheduled_at").limit(100))


@router.post("/care/slots/{slot_id}/book")
def book(slot_id: str, user=Depends(require_user)):
    authorize(user, "patient")
    slot = db.appointment_slots.find_one({"_id": slot_id})
    if not slot:
        raise HTTPException(404, "Appointment slot unavailable")
    if slot.get("patient_id") == user["patient_id"] and slot["status"] == "booked":
        return {"id": slot_id, "status": "booked"}
    if not db.hospitals.find_one({"_id": slot["hospital_id"], "active": True}) or not db.users.find_one({
        "id": slot["doctor_id"], "hospital_id": slot["hospital_id"], "role": "doctor", "disabled": {"$ne": True},
    }):
        raise HTTPException(409, "Appointment slot unavailable")
    booked = db.appointment_slots.find_one_and_update(
        {"_id": slot_id, "status": "available", "scheduled_at": {"$gt": now()}},
        {"$set": {"status": "booked", "patient_id": user["patient_id"], "booked_at": now(), "reference": uuid.uuid4().hex[:12].upper()}},
        return_document=ReturnDocument.AFTER,
    )
    if not booked:
        raise HTTPException(409, "Appointment slot unavailable")
    booked.pop("_id", None)
    return booked


@router.get("/care/consent-doctors")
def consent_doctors(user=Depends(require_user)):
    authorize(user, "patient")
    eligible = db.appointment_slots.distinct("doctor_id", {
        "patient_id": user["patient_id"],
        "status": {"$in": ["booked", "checked_in", "in_consultation", "completed"]},
    })
    return list(db.users.find(
        {"id": {"$in": eligible}, "role": "doctor", "disabled": {"$ne": True}},
        {"_id": 0, "email": 1, "full_name": 1},
    ).limit(100))


def visit_scope(user):
    if user["role"] == "patient":
        return {"patient_id": user["patient_id"]}
    authorize(user, "doctor", "admin")
    scope = {"hospital_id": staff_hospital(user), "status": {"$ne": "available"}}
    if user["role"] == "doctor":
        scope["doctor_id"] = user["sub"]
    return scope


def visits_for(user):
    return list(db.appointment_slots.find(visit_scope(user), {"_id": 0, "consultation_note": 0, "patient_id": 0}).sort("scheduled_at", -1).limit(100))


@router.get("/care/admin-overview")
def admin_overview(user=Depends(require_user)):
    authorize(user, "admin")
    hospital_id = staff_hospital(user)
    hospital = db.hospitals.find_one({"_id": hospital_id}, {"_id": 0, "name": 1, "city": 1})
    today = datetime.now(timezone.utc).date()
    days = [(today - timedelta(days=offset)).isoformat() for offset in range(6, -1, -1)]
    scope = {"hospital_id": hospital_id, "status": {"$ne": "available"}}
    counts = {key: db.appointment_slots.count_documents({**scope, "status": key})
              for key in ("booked", "checked_in", "in_consultation", "completed")}
    trend = [{"date": day, "count": db.appointment_slots.count_documents({
        **scope, "scheduled_at": {"$gte": day, "$lt": (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()},
    })} for day in days]
    return {
        "hospital": hospital,
        "statuses": counts,
        "appointments": db.appointment_slots.count_documents(scope),
        "doctors": db.users.count_documents({"hospital_id": hospital_id, "role": "doctor", "disabled": {"$ne": True}}),
        "trend": trend,
        "queue": list(db.appointment_slots.find(
            {"hospital_id": hospital_id, "status": {"$in": ["checked_in", "in_consultation"]}},
            {"_id": 0, "id": 1, "department": 1, "doctor_name": 1, "reference": 1, "status": 1},
        ).sort("checked_in_at", 1).limit(6)),
    }


@router.get("/care/visits")
def visits(user=Depends(require_user)):
    return visits_for(user)


@router.patch("/care/visits/{slot_id}")
def transition(slot_id: str, body: VisitInput, user=Depends(require_user)):
    states = {
        "cancelled": ("booked", "cancelled_at", ("patient", "admin")),
        "checked_in": ("booked", "checked_in_at", ("admin",)),
        "in_consultation": ("checked_in", "service_started_at", ("doctor",)),
        "completed": ("in_consultation", "service_completed_at", ("doctor",)),
        "no_show": ("booked", "no_show_at", ("admin",)),
    }
    previous, stamp, roles = states[body.status]
    authorize(user, *roles)
    query = {**visit_scope(user), "_id": slot_id, "status": previous}
    fields = {"status": body.status, stamp: now()}
    if body.status == "completed" and body.consultation_note.strip():
        fields["consultation_note"] = body.consultation_note.strip()
    updated = db.appointment_slots.find_one_and_update(
        query, {"$set": fields},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise HTTPException(409, "This visit cannot move to that status")
    return {key: value for key, value in updated.items() if key not in {"_id", "patient_id", "consultation_note"}}


@router.websocket("/care/live")
async def live(socket: WebSocket):
    origin = socket.headers.get("origin")
    trusted = set(CORS_ORIGINS)
    if os.getenv("PUBLIC_ORIGIN"):
        trusted.add(os.environ["PUBLIC_ORIGIN"].rstrip("/"))
    if origin not in trusted:
        await socket.close(code=1008)
        return
    await socket.accept()
    try:
        token = await asyncio.wait_for(socket.receive_text(), 8)
        if len(token) > 8192:
            await socket.close(code=1008)
            return
        last = None
        while True:
            user = await run_in_threadpool(authenticate_token, token)
            current = await run_in_threadpool(visits_for, user)
            if current != last:
                await socket.send_json(current)
                last = current
            try:
                token = await asyncio.wait_for(socket.receive_text(), 12)
            except TimeoutError:
                pass
            if len(token) > 8192:
                await socket.close(code=1008)
                return
    except WebSocketDisconnect:
        return
    except (TimeoutError, HTTPException):
        await socket.close(code=1008)
    except PyMongoError:
        await socket.close(code=1011)
