"""Complete Patient Portal API router (/api/v1/patient/*)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from backend.app.core.security import assert_patient_access, require_user
from backend.app.modules.patients import portal_service as svc

router = APIRouter(prefix="/patient", tags=["Patient Portal"])


def _require_patient(user: dict = Depends(require_user)) -> dict:
    if user.get("role") != "patient" or not user.get("patient_id"):
        raise HTTPException(403, "Patient workspace access required")
    return user


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------

class PatientBookAppointmentIn(BaseModel):
    hospital_id: str
    doctor_id: str
    department: str = ""
    scheduled_at: str
    appointment_type: Literal["in_person", "online"] = "in_person"
    reason: str = Field(default="", max_length=500)


class PatientCancelIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class PatientRescheduleIn(BaseModel):
    requested_time: str = Field(min_length=4, max_length=100)
    reason: str = Field(default="", max_length=500)


class MedicalHistoryPatchIn(BaseModel):
    patient_conditions: list[str] | None = None
    allergies: list[str] | None = None
    surgeries: list[str] | None = None
    hospitalisations: list[str] | None = None
    family_history: list[str] | None = None
    lifestyle_notes: str | None = Field(default=None, max_length=1000)


class PatientAiAskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1500)
    reportIds: list[str] = Field(default_factory=list)
    conversationId: str | None = None


class PatientAiReportSummaryIn(BaseModel):
    reportId: str
    language: Literal["en", "te", "both"] = "en"


class PatientAiCompareIn(BaseModel):
    reportIds: list[str] = Field(min_length=2, max_length=10)


class LifestyleProfileIn(BaseModel):
    daily_steps: int | None = Field(default=None, ge=0, le=100000)
    sleep_hours: float | None = Field(default=None, ge=0, le=24)
    exercise_frequency: str | None = None
    diet_quality: str | None = None
    smoking_status: str | None = None
    alcohol_units_week: float | None = Field(default=None, ge=0, le=100)
    weight_goal_kg: float | None = Field(default=None, ge=20, le=300)


class LifestyleSimulateIn(BaseModel):
    daily_steps: int = Field(default=8000, ge=0, le=100000)
    sleep_hours: float = Field(default=7.5, ge=0, le=24)
    exercise_frequency: str = "regular"
    diet_quality: str = "balanced"
    smoking_status: str = "never"
    alcohol_units_week: float = Field(default=0, ge=0, le=100)
    weight_goal_kg: float = Field(default=70, ge=20, le=300)


class SaveScenarioIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scenario: dict[str, Any]
    result: dict[str, Any] = Field(default_factory=dict)


class HealthTrackingIn(BaseModel):
    code: str
    value: float
    unit: str = ""
    recorded_at: str = ""
    notes: str = Field(default="", max_length=400)


class HealthTrackingPatchIn(BaseModel):
    value: float | None = None
    recorded_at: str | None = None
    notes: str | None = Field(default=None, max_length=400)


class ProfilePatchIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    date_of_birth: str | None = Field(default=None, max_length=30)
    gender: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=400)
    blood_group: str | None = Field(default=None, max_length=20)
    photo_url: str | None = Field(default=None, max_length=500)
    notification_preferences: dict[str, bool] | None = None


class PhotoPatchIn(BaseModel):
    photo_url: str = Field(max_length=500)


class EmergencyContactIn(BaseModel):
    name: str = Field(default="", max_length=120)
    relationship: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=40)


class GrantDoctorAccessIn(BaseModel):
    grantee_id: str = ""
    grantee_email: str = ""
    scope: str = "passport_read_and_verify"
    purpose: str = Field(default="treatment", max_length=200)
    expires_hours: int = Field(default=168, ge=1, le=8760)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/dashboard")
def get_dashboard(user=Depends(_require_patient)):
    return svc.get_patient_dashboard(user)


# Hospitals & Doctors
@router.get("/hospitals")
def get_hospitals(
    search: str = "",
    city: str = "",
    specialization: str = "",
    user=Depends(_require_patient),
):
    return svc.search_patient_hospitals(search=search, city=city, specialization=specialization)


@router.get("/hospitals/nearby")
def get_nearby_hospitals(
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    city: str = "",
    search: str = "",
    radius_km: float = Query(default=100.0, ge=1, le=500),
    user=Depends(_require_patient),
):
    return svc.search_patient_hospitals(search=search, city=city, lat=lat, lon=lon, radius_km=radius_km)


@router.get("/hospitals/{hospital_id}")
def get_hospital_detail(hospital_id: str, user=Depends(_require_patient)):
    return svc.get_patient_hospital_detail(hospital_id)


@router.get("/doctors")
def get_doctors(
    search: str = "",
    specialization: str = "",
    hospital_id: str = "",
    city: str = "",
    user=Depends(_require_patient),
):
    return svc.search_patient_doctors(search=search, specialization=specialization, hospital_id=hospital_id, city=city)


@router.get("/doctors/{doctor_id}")
def get_doctor_detail(doctor_id: str, user=Depends(_require_patient)):
    return svc.get_patient_doctor_detail(doctor_id)


@router.get("/doctors/{doctor_id}/availability")
def get_doctor_availability(doctor_id: str, date: str | None = None, user=Depends(_require_patient)):
    return svc.get_patient_doctor_availability(doctor_id, date_str=date)


# Appointments
@router.post("/appointments", status_code=201)
def post_appointment(body: PatientBookAppointmentIn, user=Depends(_require_patient)):
    return svc.book_patient_appointment(user, body.model_dump())


@router.get("/appointments")
def get_appointments(category: str = "all", user=Depends(_require_patient)):
    return svc.list_patient_appointments(user, category=category)


@router.get("/appointments/upcoming")
def get_upcoming_appointments(user=Depends(_require_patient)):
    return svc.list_patient_appointments(user, category="upcoming")


@router.get("/appointments/{appointment_id}")
def get_appointment_detail(appointment_id: str, user=Depends(_require_patient)):
    return svc.get_patient_appointment_detail(user, appointment_id)


@router.patch("/appointments/{appointment_id}/cancel")
def patch_cancel_appointment(appointment_id: str, body: PatientCancelIn | None = None, user=Depends(_require_patient)):
    return svc.cancel_patient_appointment(user, appointment_id, body.reason if body else "")


@router.post("/appointments/{appointment_id}/reschedule")
def post_reschedule_appointment(appointment_id: str, body: PatientRescheduleIn, user=Depends(_require_patient)):
    return svc.request_patient_reschedule(user, appointment_id, body.requested_time, body.reason)


@router.get("/appointments/{appointment_id}/queue-status")
def get_queue_status(appointment_id: str, user=Depends(_require_patient)):
    return svc.get_patient_appointment_queue_status(user, appointment_id)


# Medical Records
@router.get("/records/categories")
def get_record_categories(user=Depends(_require_patient)):
    return svc.RECORD_CATEGORIES


@router.post("/records/upload", status_code=201)
async def post_upload_record(
    file: UploadFile = File(...),
    category: str = Form("Other Medical Records"),
    report_date: str = Form(""),
    hospital_name: str = Form(""),
    description: str = Form(""),
    report_name: str = Form(""),
    user=Depends(_require_patient),
):
    raw = await file.read()
    profile = svc.get_patient_profile_data(user)
    return svc.ingest_shared_medical_document(
        pid=user["patient_id"],
        filename=(report_name.strip() or file.filename or "medical_report.pdf"),
        raw_bytes=raw,
        category=category,
        uploaded_by_role="patient",
        uploaded_by_uid=user["sub"],
        uploaded_by_name=profile["full_name"],
        report_date=report_date,
        hospital_name=hospital_name,
        description=description,
    )


@router.get("/records")
def get_records(category: str = "", user=Depends(_require_patient)):
    return svc.list_patient_records(user, category=category)


@router.get("/records/{record_id}")
def get_record_detail(record_id: str, user=Depends(_require_patient)):
    return svc.get_patient_record_detail(user, record_id)


@router.get("/records/{record_id}/file")
def get_record_file(record_id: str, user=Depends(_require_patient)):
    raw, filename, content_type = svc.get_patient_record_file(user, record_id)
    return Response(content=raw, media_type=content_type, headers={"Content-Disposition": f'inline; filename="{filename}"'})


@router.get("/records/{record_id}/analysis")
def get_record_analysis(record_id: str, language: Literal["en", "te", "both"] = "en", user=Depends(_require_patient)):
    return svc.get_patient_record_analysis(user, record_id, language=language)


@router.delete("/records/{record_id}")
def delete_record(record_id: str, user=Depends(_require_patient)):
    return svc.delete_patient_record(user, record_id)


# Medical History
@router.get("/medical-history")
def get_medical_history(user=Depends(_require_patient)):
    return svc.get_patient_medical_history(user)


@router.get("/medical-history/timeline")
def get_medical_timeline(user=Depends(_require_patient)):
    return svc.get_patient_medical_timeline(user)


@router.get("/medical-history/conditions")
def get_conditions(user=Depends(_require_patient)):
    h = svc.get_patient_medical_history(user)
    return {"patient_conditions": h["personal"]["patient_conditions"], "doctor_confirmed": h["doctor_confirmed_conditions"]}


@router.get("/medical-history/allergies")
def get_allergies(user=Depends(_require_patient)):
    return svc.get_patient_medical_history(user)["personal"]["allergies"]


@router.get("/medical-history/surgeries")
def get_surgeries(user=Depends(_require_patient)):
    h = svc.get_patient_medical_history(user)["personal"]
    return {"surgeries": h["surgeries"], "hospitalisations": h["hospitalisations"]}


@router.get("/medical-history/medications")
def get_medications(user=Depends(_require_patient)):
    h = svc.get_patient_medical_history(user)
    return {"prescriptions": h["prescriptions"], "medications_record": h["medications_record"]}


@router.patch("/medical-history")
def patch_medical_history(body: MedicalHistoryPatchIn, user=Depends(_require_patient)):
    return svc.update_patient_medical_history(user, body.model_dump())


# Prescriptions & Consultations
@router.get("/prescriptions")
def get_prescriptions(user=Depends(_require_patient)):
    return svc.list_patient_prescriptions(user)


@router.get("/prescriptions/active")
def get_active_prescriptions(user=Depends(_require_patient)):
    return svc.list_patient_prescriptions(user, active_only=True)


@router.get("/prescriptions/{rx_id}")
def get_prescription_detail(rx_id: str, user=Depends(_require_patient)):
    return svc.get_patient_prescription_detail(user, rx_id)


@router.get("/prescriptions/{rx_id}/pdf")
def get_prescription_pdf(rx_id: str, user=Depends(_require_patient)):
    pdf_bytes = svc.render_patient_prescription_pdf(user, rx_id)
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="prescription_{rx_id[:8]}.pdf"'})


@router.get("/consultations")
def get_consultations(user=Depends(_require_patient)):
    return svc.list_patient_consultations(user)


@router.get("/consultations/{consultation_id}")
def get_consultation_detail(consultation_id: str, user=Depends(_require_patient)):
    return svc.get_patient_consultation_detail(user, consultation_id)


@router.get("/consultations/{consultation_id}/documents")
def get_consultation_documents(consultation_id: str, user=Depends(_require_patient)):
    svc.get_patient_consultation_detail(user, consultation_id)
    return svc.list_patient_records(user, category="Consultation Documents")


# AI Assistant (RAG)
@router.post("/ai/ask")
def post_ai_ask(body: PatientAiAskIn, user=Depends(_require_patient)):
    return svc.ask_patient_ai(user, body.question, body.reportIds, body.conversationId)


@router.post("/ai/report-summary")
def post_ai_report_summary(body: PatientAiReportSummaryIn, user=Depends(_require_patient)):
    return svc.get_patient_record_analysis(user, body.reportId, language=body.language)


@router.post("/ai/compare-reports")
def post_ai_compare(body: PatientAiCompareIn, user=Depends(_require_patient)):
    return svc.compare_patient_reports(user, body.reportIds)


@router.post("/ai/medical-history-summary")
def post_ai_history_summary(user=Depends(_require_patient)):
    return svc.ask_patient_ai(user, "Summarise my available medical reports and recorded health findings in simple terms.")


@router.get("/ai/chat-history")
def get_ai_history(user=Depends(_require_patient)):
    return svc.list_patient_ai_history(user)


# HealthTwin
@router.get("/healthtwin")
def get_healthtwin(user=Depends(_require_patient)):
    return svc.get_patient_healthtwin_overview(user, force_refresh=False)


@router.post("/healthtwin/refresh")
def post_healthtwin_refresh(user=Depends(_require_patient)):
    return svc.get_patient_healthtwin_overview(user, force_refresh=True)


@router.get("/healthtwin/trends")
def get_healthtwin_trends(period: str = "all", user=Depends(_require_patient)):
    return svc.get_patient_healthtwin_trends(user, period=period)


@router.get("/healthtwin/risk-insights")
def get_healthtwin_risks(user=Depends(_require_patient)):
    ov = svc.get_patient_healthtwin_overview(user, force_refresh=False)
    return {"risks": ov["risks"], "as_of": ov["twin"].get("as_of"), "completeness": ov["completeness"]}


@router.get("/healthtwin/timeline")
def get_healthtwin_timeline(user=Depends(_require_patient)):
    return svc.get_patient_medical_timeline(user)


@router.get("/healthtwin/data-completeness")
def get_healthtwin_data_completeness(user=Depends(_require_patient)):
    return svc.get_healthtwin_completeness(user)


@router.get("/healthtwin/history")
def get_healthtwin_history(user=Depends(_require_patient)):
    return svc.get_twin_history(user["patient_id"])


# Lifestyle Simulator
@router.get("/lifestyle/profile")
def get_lifestyle(user=Depends(_require_patient)):
    return svc.get_lifestyle_profile(user)


@router.patch("/lifestyle/profile")
def patch_lifestyle(body: LifestyleProfileIn, user=Depends(_require_patient)):
    return svc.update_lifestyle_profile(user, body.model_dump())


@router.post("/lifestyle/simulate")
def post_lifestyle_simulate(body: LifestyleSimulateIn, user=Depends(_require_patient)):
    return svc.run_lifestyle_simulation(user, body.model_dump())


@router.post("/lifestyle/scenarios", status_code=201)
def post_save_scenario(body: SaveScenarioIn, user=Depends(_require_patient)):
    return svc.save_lifestyle_scenario(user, body.name, body.scenario, body.result)


@router.get("/lifestyle/scenarios")
def get_scenarios(user=Depends(_require_patient)):
    return svc.list_lifestyle_scenarios(user)


@router.delete("/lifestyle/scenarios/{scenario_id}")
def delete_scenario(scenario_id: str, user=Depends(_require_patient)):
    return svc.delete_lifestyle_scenario(user, scenario_id)


# Health Tracking
@router.post("/health-tracking", status_code=201)
def post_health_tracking(body: HealthTrackingIn, user=Depends(_require_patient)):
    return svc.add_patient_measurement(user, body.model_dump())


@router.get("/health-tracking")
def get_health_tracking(code: str = "", user=Depends(_require_patient)):
    return svc.list_patient_measurements(user, code=code)


@router.get("/health-tracking/trends")
def get_health_tracking_trends(period: str = "all", user=Depends(_require_patient)):
    return svc.get_patient_healthtwin_trends(user, period=period)


@router.patch("/health-tracking/{obs_id}")
def patch_health_tracking(obs_id: str, body: HealthTrackingPatchIn, user=Depends(_require_patient)):
    return svc.update_patient_measurement(user, obs_id, body.model_dump())


@router.delete("/health-tracking/{obs_id}")
def delete_health_tracking(obs_id: str, user=Depends(_require_patient)):
    return svc.delete_patient_measurement(user, obs_id)


# Follow-ups & Notifications
@router.get("/follow-ups")
def get_follow_ups(user=Depends(_require_patient)):
    return svc.list_patient_follow_ups(user)


@router.get("/notifications")
def get_notifications(user=Depends(_require_patient)):
    return svc.list_patient_notifications(user)


@router.get("/notifications/unread-count")
def get_unread_count(user=Depends(_require_patient)):
    return {"unread_count": svc.list_patient_notifications(user)["unread_count"]}


@router.patch("/notifications/read-all")
def patch_read_all_notifications(user=Depends(_require_patient)):
    return svc.mark_patient_notification_read(user)


@router.patch("/notifications/{notif_id}/read")
def patch_read_notification(notif_id: str, user=Depends(_require_patient)):
    return svc.mark_patient_notification_read(user, notif_id=notif_id)


# Profile & Privacy
@router.get("/profile")
def get_profile(user=Depends(_require_patient)):
    return svc.get_patient_profile_data(user)


@router.patch("/profile")
def patch_profile(body: ProfilePatchIn, user=Depends(_require_patient)):
    return svc.update_patient_profile_data(user, body.model_dump())


@router.patch("/profile/photo")
def patch_profile_photo(body: PhotoPatchIn, user=Depends(_require_patient)):
    return svc.update_patient_profile_data(user, {"photo_url": body.photo_url})


@router.get("/emergency-contact")
def get_emergency_contact(user=Depends(_require_patient)):
    return svc.get_patient_profile_data(user)["emergency_contact"]


@router.put("/emergency-contact")
@router.patch("/emergency-contact")
def put_emergency_contact(body: EmergencyContactIn, user=Depends(_require_patient)):
    return svc.update_patient_emergency_contact(user, body.model_dump())


@router.get("/privacy/permissions")
def get_privacy_permissions(user=Depends(_require_patient)):
    return svc.get_patient_privacy_permissions(user)


@router.post("/privacy/grants", status_code=201)
def post_privacy_grant(body: GrantDoctorAccessIn, user=Depends(_require_patient)):
    return svc.grant_patient_doctor_access(user, body.grantee_email or body.grantee_id, body.scope, body.purpose, body.expires_hours)


@router.delete("/privacy/grants/{consent_id}")
def delete_privacy_grant(consent_id: str, user=Depends(_require_patient)):
    return svc.revoke_patient_doctor_access(user, consent_id)
