"""Comprehensive Doctor Portal API router (/api/v1/doctor/*)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from backend.app.core.security import require_user
from backend.app.modules.doctor import service as svc

router = APIRouter(prefix="/doctor", tags=["Doctor Portal"])


def _require_doctor(user: dict = Depends(require_user)) -> dict:
    if user.get("role") != "doctor":
        raise HTTPException(403, "Doctor workspace access required")
    return user


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class AppointmentDecisionIn(BaseModel):
    reason: str = Field(default="", max_length=500)
    requested_time: str = Field(default="", max_length=80)


class ReportReviewIn(BaseModel):
    review_status: Literal["new", "ai_analysed", "pending_review", "reviewed", "follow_up_required"]
    comment: str = Field(default="", max_length=1000)


class AiAskIn(BaseModel):
    patientId: str
    question: str = Field(min_length=2, max_length=1000)
    reportIds: list[str] = Field(default_factory=list)


class AiPatientIn(BaseModel):
    patientId: str


class AiReportsIn(BaseModel):
    patientId: str
    reportIds: list[str]


class QueueActionReasonIn(BaseModel):
    reason: str = Field(default="", max_length=400)


class ConsultationCreateIn(BaseModel):
    patientId: str
    appointmentId: str = Field(default="")
    hospitalId: str = Field(default="")
    chiefComplaint: str = Field(default="", max_length=1000)
    symptoms: list[str] = Field(default_factory=list)
    vitals: dict[str, Any] = Field(default_factory=dict)
    examination: str = Field(default="", max_length=3000)
    diagnosis: list[str] = Field(default_factory=list)
    treatmentPlan: str = Field(default="", max_length=3000)
    notes: str = Field(default="", max_length=4000)


class AddendumIn(BaseModel):
    note: str = Field(min_length=2, max_length=3000)
    reason: str = Field(default="", max_length=500)


class MedicineItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    dosage: str = Field(default="", max_length=100)
    frequency: str = Field(default="Twice daily", max_length=100)
    duration: str = Field(default="5 days", max_length=100)
    route: str = Field(default="Oral", max_length=60)
    instructions: str = Field(default="", max_length=400)


class PrescriptionCreateIn(BaseModel):
    patientId: str
    patientName: str = Field(default="", max_length=150)
    consultationId: str = Field(default="", max_length=120)
    hospitalId: str = Field(default="")
    medicines: list[MedicineItem] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)


class DiscontinueIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class FollowUpCreateIn(BaseModel):
    patientId: str
    patientName: str = Field(default="", max_length=150)
    hospitalId: str = Field(default="")
    consultationId: str = Field(default="")
    followUpDate: str
    reason: str = Field(default="Clinical follow-up", max_length=500)
    instructions: str = Field(default="", max_length=1000)
    priority: Literal["normal", "urgent"] = "normal"
    appointmentType: Literal["in-person", "online"] = "in-person"


class FollowUpLinkApptIn(BaseModel):
    scheduled_at: str


class WorkingHoursIn(BaseModel):
    hospital_id: str | None = None
    day_of_week: str
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    slot_duration_min: int = Field(default=15, ge=5, le=120)
    max_patients: int = Field(default=20, ge=1, le=200)
    room_number: str = Field(default="", max_length=50)


class BlockSlotIn(BaseModel):
    hospital_id: str | None = None
    date: str
    start_time: str
    end_time: str
    reason: str = Field(default="Unavailable", max_length=300)


class LeaveRequestIn(BaseModel):
    hospital_id: str | None = None
    start_date: str
    end_date: str
    reason: str = Field(default="", max_length=500)


class DoctorProfilePatchIn(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    gender: str | None = None
    bio: str | None = None
    languages: list[str] | None = None
    photo_url: str | None = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/dashboard")
def get_dashboard(hospital_id: str | None = None, user=Depends(_require_doctor)):
    return svc.get_dashboard(user, hospital_id=hospital_id)


# Appointments
@router.get("/appointments")
def get_appointments(
    category: str | None = None,
    status: str | None = None,
    hospital_id: str | None = None,
    search: str | None = None,
    user=Depends(_require_doctor),
):
    return svc.list_doctor_appointments(user, category=category, status=status, hospital_id=hospital_id, search=search)


@router.get("/appointments/today")
def get_today_appointments(hospital_id: str | None = None, user=Depends(_require_doctor)):
    return svc.list_doctor_appointments(user, category="today", hospital_id=hospital_id)


@router.get("/appointments/upcoming")
def get_upcoming_appointments(hospital_id: str | None = None, user=Depends(_require_doctor)):
    return svc.list_doctor_appointments(user, category="upcoming", hospital_id=hospital_id)


@router.get("/appointments/calendar")
def get_calendar(hospital_id: str | None = None, start_date: str | None = None, end_date: str | None = None, user=Depends(_require_doctor)):
    return svc.get_calendar_appointments(user, hospital_id=hospital_id, start_date=start_date, end_date=end_date)


@router.get("/appointments/{appointment_id}")
def get_appointment(appointment_id: str, user=Depends(_require_doctor)):
    return svc.get_doctor_appointment_detail(user, appointment_id)


@router.patch("/appointments/{appointment_id}/confirm")
def confirm_appointment(appointment_id: str, user=Depends(_require_doctor)):
    return svc.update_doctor_appointment_status(user, appointment_id, "confirm")


@router.patch("/appointments/{appointment_id}/cancel")
def cancel_appointment(appointment_id: str, body: AppointmentDecisionIn | None = None, user=Depends(_require_doctor)):
    return svc.update_doctor_appointment_status(user, appointment_id, "cancel", reason=body.reason if body else "")


@router.patch("/appointments/{appointment_id}/reschedule-request")
def reschedule_appointment(appointment_id: str, body: AppointmentDecisionIn, user=Depends(_require_doctor)):
    return svc.update_doctor_appointment_status(user, appointment_id, "reschedule-request", reason=body.reason, requested_time=body.requested_time)


@router.patch("/appointments/{appointment_id}/complete")
def complete_appointment(appointment_id: str, user=Depends(_require_doctor)):
    return svc.update_doctor_appointment_status(user, appointment_id, "complete")


# Patients & Timeline
@router.get("/patients")
def get_patients(category: str = "all", search: str = "", hospital_id: str | None = None, user=Depends(_require_doctor)):
    return svc.list_doctor_patients(user, category=category, search=search, hospital_id=hospital_id)


@router.get("/patients/search")
def search_patients(q: str = "", user=Depends(_require_doctor)):
    return svc.list_doctor_patients(user, search=q)


@router.get("/patients/{patient_id}")
@router.get("/patients/{patient_id}/overview")
def get_patient_detail(patient_id: str, user=Depends(_require_doctor)):
    return svc.get_doctor_patient_profile(user, patient_id)


@router.get("/patients/{patient_id}/timeline")
def get_patient_timeline(patient_id: str, user=Depends(_require_doctor)):
    return svc.get_patient_timeline(user, patient_id)


@router.get("/patients/{patient_id}/records")
@router.get("/patients/{patient_id}/reports")
def get_patient_reports(patient_id: str, user=Depends(_require_doctor)):
    return svc.get_patient_reports(user, patient_id)


@router.post("/patients/{patient_id}/records/upload", status_code=201)
async def post_doctor_upload_patient_record(
    patient_id: str,
    file: UploadFile = File(...),
    category: str = Form("Doctor-Uploaded Documents"),
    report_date: str = Form(""),
    hospital_name: str = Form(""),
    description: str = Form(""),
    user=Depends(_require_doctor),
):
    raw = await file.read()
    return svc.upload_patient_document(
        user,
        patient_id,
        file.filename or "clinical_document.pdf",
        raw,
        category=category,
        report_date=report_date,
        hospital_name=hospital_name,
        description=description,
    )


@router.get("/patients/{patient_id}/consultations")
def get_patient_consultations(patient_id: str, user=Depends(_require_doctor)):
    return svc.list_consultations(user, patient_id=patient_id)


@router.get("/patients/{patient_id}/prescriptions")
def get_patient_prescriptions(patient_id: str, user=Depends(_require_doctor)):
    return svc.list_prescriptions(user, patient_id=patient_id)


# Reports Review & Binary File Viewer
@router.get("/reports/{report_id}")
def get_report(report_id: str, user=Depends(_require_doctor)):
    return svc.get_report_detail(user, report_id)


@router.get("/reports/{report_id}/file")
def get_report_file(report_id: str, user=Depends(_require_doctor)):
    raw, filename, content_type = svc.get_report_binary(user, report_id)
    return Response(content=raw, media_type=content_type, headers={"Content-Disposition": f'inline; filename="{filename}"'})


@router.patch("/reports/{report_id}/review")
def patch_report_review(report_id: str, body: ReportReviewIn, user=Depends(_require_doctor)):
    return svc.update_report_review(user, report_id, body.review_status, body.comment)


# AI Health Assistant
@router.post("/ai/patient-summary")
def post_ai_summary(body: AiPatientIn, user=Depends(_require_doctor)):
    return svc.generate_ai_patient_summary(user, body.patientId)


@router.post("/ai/ask")
def post_ai_ask(body: AiAskIn, user=Depends(_require_doctor)):
    return svc.ask_ai_about_patient(user, body.patientId, body.question, body.reportIds)


@router.post("/ai/analyse-report")
@router.post("/ai/compare-reports")
def post_ai_reports(body: AiReportsIn, user=Depends(_require_doctor)):
    return svc.analyse_or_compare_reports(user, body.patientId, body.reportIds)


@router.get("/ai/health-trends/{patient_id}")
def get_ai_trends(patient_id: str, user=Depends(_require_doctor)):
    return svc.get_health_trends(user, patient_id)


@router.post("/ai/risk-insights")
def post_ai_risks(body: AiPatientIn, user=Depends(_require_doctor)):
    return svc.get_ai_risk_insights(user, body.patientId)


@router.get("/ai/history/{patient_id}")
def get_ai_history(patient_id: str, user=Depends(_require_doctor)):
    return svc.list_ai_history(user, patient_id)


# Live Queue
@router.get("/queue/today")
def get_queue_today(hospital_id: str | None = None, user=Depends(_require_doctor)):
    return svc.get_doctor_queue(user, hospital_id=hospital_id, history=False)


@router.get("/queue/history")
def get_queue_history(hospital_id: str | None = None, user=Depends(_require_doctor)):
    return svc.get_doctor_queue(user, hospital_id=hospital_id, history=True)


@router.patch("/queue/{queue_id}/{action}")
def patch_queue(queue_id: str, action: str, body: QueueActionReasonIn | None = None, user=Depends(_require_doctor)):
    return svc.transition_doctor_queue(user, queue_id, action, reason=body.reason if body else "")


# Consultations
@router.post("/consultations", status_code=201)
def post_consultation(body: ConsultationCreateIn, user=Depends(_require_doctor)):
    return svc.create_consultation(user, body.model_dump())


@router.get("/consultations")
def get_consultations(patient_id: str | None = None, status: str | None = None, user=Depends(_require_doctor)):
    return svc.list_consultations(user, patient_id=patient_id, status=status)


@router.get("/consultations/{consultation_id}")
def get_consultation(consultation_id: str, user=Depends(_require_doctor)):
    return svc.get_consultation(user, consultation_id)


@router.patch("/consultations/{consultation_id}")
def patch_consultation(consultation_id: str, body: dict[str, Any], user=Depends(_require_doctor)):
    return svc.update_consultation_draft(user, consultation_id, body)


@router.post("/consultations/{consultation_id}/finalise")
def post_finalise_consultation(consultation_id: str, user=Depends(_require_doctor)):
    return svc.finalise_consultation(user, consultation_id)


@router.post("/consultations/{consultation_id}/addendum")
def post_consultation_addendum(consultation_id: str, body: AddendumIn, user=Depends(_require_doctor)):
    return svc.add_consultation_addendum(user, consultation_id, body.note, body.reason)


# Prescriptions & PDF
@router.post("/prescriptions", status_code=201)
def post_prescription(body: PrescriptionCreateIn, user=Depends(_require_doctor)):
    return svc.create_prescription(user, body.model_dump())


@router.get("/prescriptions")
def get_prescriptions(patient_id: str | None = None, status: str | None = None, user=Depends(_require_doctor)):
    return svc.list_prescriptions(user, patient_id=patient_id, status=status)


@router.patch("/prescriptions/{rx_id}")
def patch_prescription(rx_id: str, body: dict[str, Any], user=Depends(_require_doctor)):
    return svc.update_prescription_draft(user, rx_id, body)


@router.post("/prescriptions/{rx_id}/finalise")
def post_finalise_prescription(rx_id: str, user=Depends(_require_doctor)):
    return svc.finalise_prescription(user, rx_id)


@router.patch("/prescriptions/{rx_id}/discontinue")
def patch_discontinue_prescription(rx_id: str, body: DiscontinueIn | None = None, user=Depends(_require_doctor)):
    return svc.discontinue_prescription(user, rx_id, body.reason if body else "")


@router.get("/prescriptions/{rx_id}/pdf")
def get_prescription_pdf(rx_id: str, user=Depends(_require_doctor)):
    pdf_bytes = svc.render_prescription_pdf(user, rx_id)
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{rx_id}.pdf"'})


# Follow-ups
@router.post("/follow-ups", status_code=201)
def post_follow_up(body: FollowUpCreateIn, user=Depends(_require_doctor)):
    return svc.create_follow_up(user, body.model_dump())


@router.get("/follow-ups")
def get_follow_ups(filter_kind: str = "all", user=Depends(_require_doctor)):
    return svc.list_follow_ups(user, filter_kind=filter_kind)


@router.patch("/follow-ups/{follow_up_id}")
def patch_follow_up(follow_up_id: str, body: dict[str, Any], user=Depends(_require_doctor)):
    return svc.update_follow_up(user, follow_up_id, body)


@router.patch("/follow-ups/{follow_up_id}/complete")
def patch_complete_follow_up(follow_up_id: str, user=Depends(_require_doctor)):
    return svc.update_follow_up(user, follow_up_id, {"status": "completed"})


@router.post("/follow-ups/{follow_up_id}/appointment", status_code=201)
def post_follow_up_appointment(follow_up_id: str, body: FollowUpLinkApptIn, user=Depends(_require_doctor)):
    return svc.create_linked_follow_up_appointment(user, follow_up_id, body.scheduled_at)


# Schedule & Leave Requests
@router.get("/schedule")
def get_schedule(user=Depends(_require_doctor)):
    return svc.get_doctor_schedule(user)


@router.put("/schedule/working-hours")
@router.patch("/schedule/working-hours")
def put_working_hours(body: WorkingHoursIn, user=Depends(_require_doctor)):
    return svc.upsert_working_hours(user, body.model_dump())


@router.post("/schedule/block-slot", status_code=201)
def post_block_slot(body: BlockSlotIn, user=Depends(_require_doctor)):
    return svc.block_doctor_slot(user, body.model_dump())


@router.delete("/schedule/block-slot/{block_id}")
def delete_block_slot(block_id: str, user=Depends(_require_doctor)):
    return svc.delete_blocked_slot(user, block_id)


@router.post("/leave-requests", status_code=201)
def post_leave_request(body: LeaveRequestIn, user=Depends(_require_doctor)):
    return svc.submit_leave_request(user, body.model_dump())


@router.delete("/leave-requests/{leave_id}")
def delete_leave_request(leave_id: str, user=Depends(_require_doctor)):
    return svc.cancel_leave_request(user, leave_id)


# Notifications, Analytics, Profile
@router.get("/notifications")
def get_notifications(user=Depends(_require_doctor)):
    return svc.list_doctor_notifications(user)


@router.patch("/notifications/{notif_id}/read")
def patch_notif_read(notif_id: str, user=Depends(_require_doctor)):
    return svc.mark_doctor_notification_read(user, notif_id)


@router.patch("/notifications/read-all")
def patch_all_notifs_read(user=Depends(_require_doctor)):
    return svc.mark_doctor_notification_read(user, None)


@router.get("/analytics/overview")
def get_analytics(hospital_id: str | None = None, user=Depends(_require_doctor)):
    return svc.get_doctor_analytics(user, hospital_id=hospital_id)


@router.get("/profile")
def get_profile(user=Depends(_require_doctor)):
    return svc.get_doctor_profile(user)


@router.patch("/profile")
def patch_profile(body: DoctorProfilePatchIn, user=Depends(_require_doctor)):
    return svc.update_doctor_profile(user, body.model_dump())


@router.get("/hospitals")
def get_hospitals(user=Depends(_require_doctor)):
    return svc.get_doctor_profile(user)["hospitals"]


@router.patch("/settings")
def patch_settings(body: dict[str, Any], user=Depends(_require_doctor)):
    return svc.update_doctor_settings(user, body)
