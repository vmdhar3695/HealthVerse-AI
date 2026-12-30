"""Comprehensive Admin Portal API router (/api/v1/admin/*)."""

from __future__ import annotations

import os
from typing import Any, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from backend.app.core.security import require_user
from backend.app.modules.admin import service as svc
from backend.app.modules.maps import service as maps_svc
from backend.app.modules.notifications import service as notif_svc

router = APIRouter(prefix="/admin", tags=["Admin Portal"])


def _request_base_url(request: Request) -> str:
    origin = (request.headers.get("origin") or "").strip()
    if origin.startswith(("http://", "https://")):
        return origin.rstrip("/")
    ref = (request.headers.get("referer") or "").strip()
    if ref.startswith(("http://", "https://")):
        parsed = urlparse(ref)
        return f"{parsed.scheme}://{parsed.netloc}"
    fwd_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    if fwd_host:
        fwd_proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
        return f"{fwd_proto}://{fwd_host}".rstrip("/")
    public_origin = os.getenv("PUBLIC_ORIGIN", "").strip().rstrip("/")
    if public_origin.startswith(("http://", "https://")):
        return public_origin
    return "http://localhost:5173"


def _require_admin(user: dict = Depends(require_user)) -> dict:
    if user.get("role") not in {"admin", "super_admin"}:
        raise HTTPException(403, "Administrator workspace access required")
    return user


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------

class HospitalCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    hospital_type: Literal["government", "private", "charitable", "clinic", "specialty", "other"] = "private"
    registration_number: str = Field(default="", max_length=100)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40)
    emergency_phone: str = Field(default="", max_length=40)
    website: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=400)
    city: str = Field(min_length=2, max_length=120)
    state: str = Field(default="", max_length=120)
    pincode: str = Field(default="", max_length=20)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    facilities: list[str] = Field(default_factory=list, max_length=40)
    departments: list[str] = Field(default_factory=list, max_length=40)
    operating_hours: dict[str, str] = Field(default_factory=dict)
    emergency_24x7: bool = True
    ambulance_available: bool = False
    icu_available: bool = False
    pharmacy_available: bool = True
    lab_available: bool = True
    admin_email: str = Field(default="", max_length=200)
    auto_approve: bool = True


class HospitalUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    hospital_type: str | None = None
    registration_number: str | None = None
    email: str | None = None
    phone: str | None = None
    emergency_phone: str | None = None
    website: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    facilities: list[str] | None = None
    operating_hours: dict[str, str] | None = None
    emergency_24x7: bool | None = None
    ambulance_available: bool | None = None
    icu_available: bool | None = None
    pharmacy_available: bool | None = None
    lab_available: bool | None = None


class HospitalStatusIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class DepartmentCreateIn(BaseModel):
    hospital_id: str | None = None
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(default="", max_length=20)
    description: str = Field(default="", max_length=500)
    head_doctor_id: str = Field(default="", max_length=100)
    floor: str = Field(default="Ground", max_length=50)
    room_numbers: list[str] = Field(default_factory=list, max_length=30)
    consultation_fee: float = Field(default=500, ge=0, le=100000)


class DepartmentUpdateIn(BaseModel):
    name: str | None = None
    code: str | None = None
    description: str | None = None
    head_doctor_id: str | None = None
    floor: str | None = None
    room_numbers: list[str] | None = None
    consultation_fee: float | None = Field(default=None, ge=0, le=100000)
    status: Literal["active", "inactive"] | None = None


class DoctorCreateIn(BaseModel):
    hospital_id: str | None = None
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=200)
    phone: str = Field(default="", max_length=40)
    specialization: str = Field(default="General Medicine", max_length=120)
    department_id: str = Field(default="", max_length=100)
    department_name: str = Field(default="General", max_length=120)
    qualification: str = Field(default="MBBS, MD", max_length=150)
    experience_years: int = Field(default=3, ge=0, le=70)
    license_number: str = Field(default="", max_length=100)
    consultation_fee: float = Field(default=500, ge=0, le=100000)
    avg_consultation_min: int = Field(default=15, ge=5, le=120)
    bio: str = Field(default="", max_length=1000)


class DoctorUpdateIn(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    specialization: str | None = None
    department_id: str | None = None
    department_name: str | None = None
    qualification: str | None = None
    experience_years: int | None = Field(default=None, ge=0, le=70)
    license_number: str | None = None
    consultation_fee: float | None = Field(default=None, ge=0, le=100000)
    avg_consultation_min: int | None = Field(default=None, ge=5, le=120)
    bio: str | None = None
    status: Literal["active", "inactive", "on_leave"] | None = None


class DoctorVerifyIn(BaseModel):
    decision: Literal["verified", "rejected", "pending"]
    note: str = Field(default="", max_length=500)


class DoctorAssignIn(BaseModel):
    hospital_id: str
    department_name: str = Field(min_length=2, max_length=120)
    is_primary: bool = False


class ScheduleCreateIn(BaseModel):
    hospital_id: str | None = None
    doctor_id: str
    department_name: str = Field(default="General", max_length=120)
    day_of_week: str
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    slot_duration_min: int = Field(default=15, ge=5, le=120)
    max_patients: int = Field(default=20, ge=1, le=200)
    room_number: str = Field(default="", max_length=40)


class LeaveIn(BaseModel):
    leave_date: str | None = None
    status: Literal["active", "leave", "cancelled"] = "leave"


class StaffCreateIn(BaseModel):
    hospital_id: str | None = None
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=200)
    phone: str = Field(default="", max_length=40)
    role: str
    department: str = Field(default="Operations", max_length=120)
    shift: str = Field(default="Day (08:00-16:00)", max_length=80)
    permissions: list[str] | None = None


class StaffUpdateIn(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    role: str | None = None
    department: str | None = None
    shift: str | None = None
    permissions: list[str] | None = None
    status: Literal["active", "inactive"] | None = None


class RolePolicyIn(BaseModel):
    hospital_id: str | None = None
    role: str
    permissions: list[str]


class WalkinPatientIn(BaseModel):
    hospital_id: str | None = None
    full_name: str = Field(min_length=2, max_length=150)
    age: int = Field(default=30, ge=0, le=130)
    gender: str = Field(default="unspecified", max_length=32)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=400)
    emergency_contact_name: str = Field(default="", max_length=150)
    emergency_contact_phone: str = Field(default="", max_length=40)
    blood_group: str = Field(default="", max_length=12)


class AccessRequestIn(BaseModel):
    hospital_id: str | None = None
    patient_id: str
    doctor_email: str
    reason: str = Field(default="Continuity of care review", max_length=500)


class AdminAppointmentIn(BaseModel):
    hospital_id: str | None = None
    doctor_id: str
    department: str = Field(default="General", max_length=120)
    scheduled_at: str
    patient_id: str | None = None
    patient_name: str = Field(default="Registered Patient", max_length=150)
    patient_email: str = Field(default="", max_length=200)
    reason: str = Field(default="OPD Consultation", max_length=400)


class RescheduleIn(BaseModel):
    new_scheduled_at: str


class WalkinQueueIn(BaseModel):
    hospital_id: str | None = None
    department: str = Field(default="General", max_length=120)
    doctor_id: str = Field(default="")
    doctor_name: str = Field(default="")
    patient_name: str = Field(default="Walk-in Patient", max_length=150)
    appointment_id: str = Field(default="")
    acuity: Literal["emergency", "urgent", "normal"] = "normal"


class QueueActionIn(BaseModel):
    hospital_id: str | None = None
    id: str | None = None
    token: str | None = None
    department: str | None = None
    acuity: Literal["emergency", "urgent", "normal"] | None = None
    doctor_id: str | None = None
    doctor_name: str | None = None


class WardCreateIn(BaseModel):
    hospital_id: str | None = None
    name: str = Field(min_length=2, max_length=120)
    ward_type: str = Field(default="general", max_length=60)
    floor: str = Field(default="1", max_length=40)
    capacity: int = Field(default=10, ge=1, le=200)
    initial_beds: int = Field(default=0, ge=0, le=40)


class BedCreateIn(BaseModel):
    hospital_id: str | None = None
    ward_id: str
    bed_number: str = Field(min_length=1, max_length=40)
    bed_type: str = Field(default="general", max_length=60)


class BedStatusIn(BaseModel):
    status: Literal["available", "occupied", "maintenance", "cleaning"]
    occupant_ref: str = Field(default="", max_length=120)


class RoomCreateIn(BaseModel):
    hospital_id: str | None = None
    room_number: str = Field(min_length=1, max_length=40)
    room_type: str = Field(default="consultation", max_length=60)
    department: str = Field(default="General", max_length=120)
    floor: str = Field(default="1", max_length=40)


class EquipmentCreateIn(BaseModel):
    hospital_id: str | None = None
    name: str = Field(min_length=2, max_length=150)
    category: str = Field(default="Diagnostics", max_length=100)
    serial_number: str = Field(default="", max_length=100)
    department: str = Field(default="General", max_length=120)
    status: Literal["operational", "in_use", "maintenance", "offline"] = "operational"
    last_maintenance: str = Field(default="")


class EquipmentStatusIn(BaseModel):
    status: Literal["operational", "in_use", "maintenance", "offline"]


class SendNotificationIn(BaseModel):
    hospital_id: str | None = None
    recipient_email: str
    template_key: str = "custom"
    subject: str = Field(default="HealthVerse AI Notification", max_length=200)
    title: str = Field(default="HealthVerse AI Notification", max_length=200)
    message: str = Field(default="", max_length=2000)
    context: dict[str, Any] = Field(default_factory=dict)


class OtpIssueIn(BaseModel):
    email: str
    purpose: str = "verification"
    hospital_id: str | None = None


class OtpVerifyIn(BaseModel):
    email: str
    code: str
    purpose: str = "verification"


class SettingsUpdateIn(BaseModel):
    hospital_id: str | None = None
    timezone: str | None = None
    slot_duration_min: int | None = Field(default=None, ge=5, le=120)
    allow_walkins: bool | None = None
    auto_queue_notifications: bool | None = None
    emergency_fast_track: bool | None = None
    maintenance_mode: bool | None = None
    clinical_disclaimer: str | None = None
    operating_hours: dict[str, str] | None = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/hospitals")
def get_hospitals(status: str | None = None, city: str | None = None, search: str | None = None, user=Depends(_require_admin)):
    return svc.list_hospitals(user, status=status, city=city, search=search)


@router.post("/hospitals", status_code=201)
def post_hospital(body: HospitalCreateIn, request: Request, user=Depends(_require_admin)):
    return svc.create_hospital(user, body.model_dump(), base_url=_request_base_url(request))


@router.get("/hospitals/{hospital_id}")
def get_hospital(hospital_id: str, user=Depends(_require_admin)):
    return svc.get_hospital_detail(user, hospital_id)


@router.put("/hospitals/{hospital_id}")
@router.patch("/hospitals/{hospital_id}")
def put_hospital(hospital_id: str, body: HospitalUpdateIn, user=Depends(_require_admin)):
    return svc.update_hospital(user, hospital_id, body.model_dump())


@router.patch("/hospitals/{hospital_id}/approve")
def approve_hospital(hospital_id: str, body: HospitalStatusIn | None = None, user=Depends(_require_admin)):
    return svc.transition_hospital_status(user, hospital_id, "approved", body.reason if body else "")


@router.patch("/hospitals/{hospital_id}/reject")
def reject_hospital(hospital_id: str, body: HospitalStatusIn | None = None, user=Depends(_require_admin)):
    return svc.transition_hospital_status(user, hospital_id, "rejected", body.reason if body else "")


@router.patch("/hospitals/{hospital_id}/suspend")
def suspend_hospital(hospital_id: str, body: HospitalStatusIn | None = None, user=Depends(_require_admin)):
    return svc.transition_hospital_status(user, hospital_id, "suspended", body.reason if body else "")


@router.delete("/hospitals/{hospital_id}")
def delete_hospital(hospital_id: str, user=Depends(_require_admin)):
    return svc.archive_hospital(user, hospital_id)


@router.get("/hospitals/{hospital_id}/stats")
def hospital_stats(hospital_id: str, user=Depends(_require_admin)):
    return svc.get_hospital_stats(user, hospital_id)


# Departments
@router.get("/departments")
def get_departments(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_departments(user, hospital_id=hospital_id)


@router.post("/departments", status_code=201)
def post_department(body: DepartmentCreateIn, user=Depends(_require_admin)):
    return svc.create_department(user, body.model_dump())


@router.put("/departments/{department_id}")
@router.patch("/departments/{department_id}")
def put_department(department_id: str, body: DepartmentUpdateIn, user=Depends(_require_admin)):
    return svc.update_department(user, department_id, body.model_dump())


@router.delete("/departments/{department_id}")
def delete_department(department_id: str, user=Depends(_require_admin)):
    return svc.archive_department(user, department_id)


# Doctors & Schedules
@router.get("/doctors")
def get_doctors(
    hospital_id: str | None = None,
    department: str | None = None,
    verification_status: str | None = None,
    status: str | None = None,
    search: str | None = None,
    user=Depends(_require_admin),
):
    return svc.list_doctors(
        user,
        hospital_id=hospital_id,
        department=department,
        verification_status=verification_status,
        status=status,
        search=search,
    )


@router.post("/doctors", status_code=201)
def post_doctor(body: DoctorCreateIn, request: Request, user=Depends(_require_admin)):
    return svc.create_doctor(user, body.model_dump(), base_url=_request_base_url(request))


@router.post("/doctors/{doctor_id}/resend-invite")
def post_resend_doctor_invite(doctor_id: str, request: Request, user=Depends(_require_admin)):
    return svc.resend_doctor_invite(user, doctor_id, base_url=_request_base_url(request))


@router.put("/doctors/{doctor_id}")
@router.patch("/doctors/{doctor_id}")
def put_doctor(doctor_id: str, body: DoctorUpdateIn, user=Depends(_require_admin)):
    return svc.update_doctor(user, doctor_id, body.model_dump())


@router.delete("/doctors/{doctor_id}")
def delete_doctor(doctor_id: str, user=Depends(_require_admin)):
    return svc.archive_doctor(user, doctor_id)


@router.patch("/doctors/{doctor_id}/verify")
def patch_verify_doctor(doctor_id: str, body: DoctorVerifyIn, user=Depends(_require_admin)):
    return svc.verify_doctor(user, doctor_id, body.decision, body.note)


@router.post("/doctors/{doctor_id}/assign-hospital", status_code=201)
def post_assign_doctor(doctor_id: str, body: DoctorAssignIn, user=Depends(_require_admin)):
    return svc.assign_doctor_hospital(user, doctor_id, body.hospital_id, body.department_name, body.is_primary)


@router.get("/doctors/schedules")
def get_schedules(hospital_id: str | None = None, doctor_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_doctor_schedules(user, hospital_id=hospital_id, doctor_id=doctor_id)


@router.post("/doctors/schedules", status_code=201)
def post_schedule(body: ScheduleCreateIn, user=Depends(_require_admin)):
    return svc.create_doctor_schedule(user, body.model_dump())


@router.put("/doctors/schedules/{schedule_id}")
@router.patch("/doctors/schedules/{schedule_id}")
def put_schedule(schedule_id: str, body: dict[str, Any], user=Depends(_require_admin)):
    return svc.update_doctor_schedule(user, schedule_id, body)


@router.delete("/doctors/schedules/{schedule_id}")
def delete_schedule(schedule_id: str, user=Depends(_require_admin)):
    return svc.delete_doctor_schedule(user, schedule_id)


@router.patch("/doctors/schedules/{schedule_id}/leave")
def patch_schedule_leave(schedule_id: str, body: LeaveIn, user=Depends(_require_admin)):
    return svc.mark_doctor_leave(user, schedule_id, body.leave_date, body.status)


@router.get("/doctors/availability")
def get_availability(hospital_id: str | None = None, doctor_id: str | None = None, user=Depends(_require_admin)):
    return svc.check_doctor_availability(user, hospital_id=hospital_id, doctor_id=doctor_id)


@router.get("/leave-requests")
def get_admin_leave_requests(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_leave_requests(user, hospital_id=hospital_id)


@router.patch("/leave-requests/{leave_id}/{decision}")
def patch_admin_leave_decision(leave_id: str, decision: str, body: dict[str, Any] | None = None, user=Depends(_require_admin)):
    return svc.review_leave_request(user, leave_id, decision, (body or {}).get("note", ""))


# Staff & RBAC
@router.get("/staff")
def get_staff(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_staff(user, hospital_id=hospital_id)


@router.post("/staff", status_code=201)
def post_staff(body: StaffCreateIn, request: Request, user=Depends(_require_admin)):
    return svc.create_staff(user, body.model_dump(), base_url=_request_base_url(request))


@router.put("/staff/{staff_id}")
@router.patch("/staff/{staff_id}")
def put_staff(staff_id: str, body: StaffUpdateIn, user=Depends(_require_admin)):
    return svc.update_staff(user, staff_id, body.model_dump())


@router.delete("/staff/{staff_id}")
def delete_staff(staff_id: str, user=Depends(_require_admin)):
    return svc.archive_staff(user, staff_id)


@router.post("/staff/{staff_id}/resend-invite")
def post_resend_staff_invite(staff_id: str, request: Request, user=Depends(_require_admin)):
    return svc.resend_staff_invite(user, staff_id, base_url=_request_base_url(request))


@router.get("/staff/roles")
def get_role_matrix(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.get_role_permissions_matrix(user, hospital_id=hospital_id)


@router.put("/staff/roles")
def put_role_matrix(body: RolePolicyIn, user=Depends(_require_admin)):
    return svc.update_role_permissions(user, body.role, body.permissions, body.hospital_id)


# Operational Patients & Access Requests
@router.get("/patients")
def get_patients(hospital_id: str | None = None, search: str | None = None, user=Depends(_require_admin)):
    return svc.list_operational_patients(user, hospital_id=hospital_id, search=search)


@router.post("/patients", status_code=201)
def post_patient(body: WalkinPatientIn, request: Request, user=Depends(_require_admin)):
    return svc.register_walkin_patient(user, body.model_dump(), base_url=_request_base_url(request))


@router.put("/patients/{patient_id}")
@router.patch("/patients/{patient_id}")
def put_patient(patient_id: str, body: dict[str, Any], user=Depends(_require_admin)):
    return svc.update_operational_patient(user, patient_id, body)


@router.delete("/patients/{patient_id}")
def delete_patient(patient_id: str, user=Depends(_require_admin)):
    return svc.archive_operational_patient(user, patient_id)


@router.get("/patients/{patient_id}/appointments")
def get_patient_appts(patient_id: str, hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_patient_operational_appointments(user, patient_id, hospital_id=hospital_id)


@router.get("/access-requests")
def get_access_requests(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_access_requests(user, hospital_id=hospital_id)


@router.post("/access-requests", status_code=201)
def post_access_request(body: AccessRequestIn, user=Depends(_require_admin)):
    return svc.create_access_request(user, body.model_dump())


# Appointments
@router.get("/appointments")
def get_appointments(
    hospital_id: str | None = None,
    status: str | None = None,
    department: str | None = None,
    doctor_id: str | None = None,
    search: str | None = None,
    user=Depends(_require_admin),
):
    return svc.list_appointments(
        user, hospital_id=hospital_id, status=status, department=department, doctor_id=doctor_id, search=search
    )


@router.post("/appointments", status_code=201)
def post_appointment(body: AdminAppointmentIn, user=Depends(_require_admin)):
    return svc.book_admin_appointment(user, body.model_dump())


@router.patch("/appointments/{slot_id}/confirm")
def patch_confirm_appointment(slot_id: str, user=Depends(_require_admin)):
    return svc.transition_appointment(user, slot_id, "confirm")


@router.patch("/appointments/{slot_id}/check-in")
def patch_checkin_appointment(slot_id: str, user=Depends(_require_admin)):
    return svc.transition_appointment(user, slot_id, "checked_in")


@router.patch("/appointments/{slot_id}/complete")
def patch_complete_appointment(slot_id: str, user=Depends(_require_admin)):
    return svc.transition_appointment(user, slot_id, "completed")


@router.patch("/appointments/{slot_id}/cancel")
def patch_cancel_appointment(slot_id: str, user=Depends(_require_admin)):
    return svc.transition_appointment(user, slot_id, "cancelled")


@router.patch("/appointments/{slot_id}/no-show")
def patch_noshow_appointment(slot_id: str, user=Depends(_require_admin)):
    return svc.transition_appointment(user, slot_id, "no_show")


@router.patch("/appointments/{slot_id}/reschedule")
def patch_reschedule_appointment(slot_id: str, body: RescheduleIn, user=Depends(_require_admin)):
    return svc.transition_appointment(user, slot_id, "reschedule", body.new_scheduled_at)


# Live Queue
@router.get("/queues/live")
def get_live_queue(hospital_id: str | None = None, department: str | None = None, user=Depends(_require_admin)):
    return svc.get_live_queue(user, hospital_id=hospital_id, department=department)


@router.post("/queues/walk-in", status_code=201)
def post_walkin_queue(body: WalkinQueueIn, user=Depends(_require_admin)):
    return svc.create_walkin_queue_entry(user, body.model_dump())


@router.patch("/queues/{action}")
def patch_queue_action(action: str, body: QueueActionIn, user=Depends(_require_admin)):
    return svc.perform_queue_action(user, action, body.model_dump())


# Wards, Beds, Rooms, Equipment
@router.get("/wards")
def get_wards(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_wards(user, hospital_id=hospital_id)


@router.post("/wards", status_code=201)
def post_ward(body: WardCreateIn, user=Depends(_require_admin)):
    return svc.create_ward(user, body.model_dump())


@router.delete("/wards/{ward_id}")
def delete_ward(ward_id: str, user=Depends(_require_admin)):
    return svc.delete_ward(user, ward_id)


@router.get("/beds")
def get_beds(hospital_id: str | None = None, ward_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_beds(user, hospital_id=hospital_id, ward_id=ward_id)


@router.post("/beds", status_code=201)
def post_bed(body: BedCreateIn, user=Depends(_require_admin)):
    return svc.create_bed(user, body.model_dump())


@router.delete("/beds/{bed_id}")
def delete_bed(bed_id: str, user=Depends(_require_admin)):
    return svc.delete_bed(user, bed_id)


@router.patch("/beds/{bed_id}/status")
def patch_bed_status(bed_id: str, body: BedStatusIn, user=Depends(_require_admin)):
    return svc.update_bed_status(user, bed_id, body.status, body.occupant_ref)


@router.get("/rooms")
def get_rooms(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_rooms(user, hospital_id=hospital_id)


@router.post("/rooms", status_code=201)
def post_room(body: RoomCreateIn, user=Depends(_require_admin)):
    return svc.create_room(user, body.model_dump())


@router.put("/rooms/{room_id}")
@router.patch("/rooms/{room_id}")
def put_room(room_id: str, body: dict[str, Any], user=Depends(_require_admin)):
    return svc.update_room(user, room_id, body)


@router.delete("/rooms/{room_id}")
def delete_room(room_id: str, user=Depends(_require_admin)):
    return svc.delete_room(user, room_id)


@router.get("/equipment")
def get_equipment(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.list_equipment(user, hospital_id=hospital_id)


@router.post("/equipment", status_code=201)
def post_equipment(body: EquipmentCreateIn, user=Depends(_require_admin)):
    return svc.create_equipment(user, body.model_dump())


@router.put("/equipment/{equipment_id}")
@router.patch("/equipment/{equipment_id}")
def put_equipment(equipment_id: str, body: dict[str, Any], user=Depends(_require_admin)):
    return svc.update_equipment(user, equipment_id, body)


@router.delete("/equipment/{equipment_id}")
def delete_equipment(equipment_id: str, user=Depends(_require_admin)):
    return svc.delete_equipment(user, equipment_id)


@router.patch("/equipment/{equipment_id}/status")
def patch_equipment_status(equipment_id: str, body: EquipmentStatusIn, user=Depends(_require_admin)):
    return svc.update_equipment_status(user, equipment_id, body.status)


# Analytics, CSV Export, Notifications, Maps, Audit, Settings
@router.get("/analytics/overview")
def get_analytics(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.get_dashboard_analytics(user, hospital_id=hospital_id)


@router.get("/analytics/export/{kind}")
def get_analytics_csv(kind: str, hospital_id: str | None = None, user=Depends(_require_admin)):
    csv_text = svc.export_csv_report(user, kind, hospital_id=hospital_id)
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=healthverse_{kind}.csv"},
    )


@router.get("/notifications")
def get_notifications(hospital_id: str | None = None, user=Depends(_require_admin)):
    hid = svc.resolve_hospital_scope(user, hospital_id, allow_unassigned_read=True)
    return notif_svc.list_notifications(hospital_id=hid)


@router.post("/notifications/send", status_code=201)
def post_send_notification(body: SendNotificationIn, request: Request, user=Depends(_require_admin)):
    hid = svc.resolve_hospital_scope(user, body.hospital_id)
    base_url = _request_base_url(request)
    ctx = {**body.context, "subject": body.subject, "title": body.title, "message": body.message}
    if body.template_key in {"doctor_invited", "staff_invited", "patient_invited"} and "token=" not in str(ctx.get("invite_url") or ""):
        ctx["invite_url"] = svc.refresh_invite_url_for_email(
            body.recipient_email,
            hospital_id=hid,
            base_url=base_url,
            template_key=body.template_key,
            context=ctx,
        )
    return notif_svc.send_email_notification(
        body.recipient_email,
        body.template_key,
        ctx,
        hospital_id=hid,
        actor_uid=user["sub"],
    )


@router.post("/notifications/{email_log_id}/retry")
def post_retry_notification(email_log_id: str, request: Request, hospital_id: str | None = None, user=Depends(_require_admin)):
    hid = svc.resolve_hospital_scope(user, hospital_id)
    return notif_svc.retry_email_log(email_log_id, hospital_id=hid, base_url=_request_base_url(request))


@router.post("/otp/issue", status_code=201)
def post_issue_otp(body: OtpIssueIn, user=Depends(_require_admin)):
    hid = svc.resolve_hospital_scope(user, body.hospital_id)
    return notif_svc.issue_email_otp(body.email, body.purpose, hospital_id=hid)


@router.post("/otp/verify")
def post_verify_otp(body: OtpVerifyIn, user=Depends(_require_admin)):
    return notif_svc.verify_email_otp(body.email, body.code, body.purpose)


@router.get("/maps/geocode")
def get_geocode(q: str = Query(min_length=2), limit: int = Query(default=5, ge=1, le=10), user=Depends(_require_admin)):
    return maps_svc.geocode_address(q, limit=limit)


@router.get("/maps/reverse")
def get_reverse(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180), user=Depends(_require_admin)):
    return maps_svc.reverse_geocode(lat, lon)


@router.get("/maps/directions")
def get_map_directions(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    user=Depends(_require_admin),
):
    return maps_svc.get_directions(start_lat, start_lon, end_lat, end_lon)


@router.get("/audits")
def get_admin_audits(hospital_id: str | None = None, action: str | None = None, user=Depends(_require_admin)):
    return svc.list_admin_audit_logs(user, hospital_id=hospital_id, action_filter=action)


@router.get("/settings")
def get_settings(hospital_id: str | None = None, user=Depends(_require_admin)):
    return svc.get_admin_settings(user, hospital_id=hospital_id)


@router.put("/settings")
@router.patch("/settings")
def put_settings(body: SettingsUpdateIn, user=Depends(_require_admin)):
    return svc.update_admin_settings(user, body.model_dump(), hospital_id=body.hospital_id)
