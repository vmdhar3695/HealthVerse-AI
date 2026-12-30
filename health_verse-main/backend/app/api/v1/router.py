"""API v1 router unifying all HealthVerse AI modules and portals."""

from __future__ import annotations

import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile

from fastapi.responses import Response

from backend.app.core.config import ARTIFACTS_DIR, DEMO_MODE, MONGO_DB, ROOT_DIR
from backend.app.core.database import db
from backend.app.core.security import assert_patient_access, doctor_consent_filter, get_optional_user, require_super_admin, require_user
from backend.app.modules.auth.service import demo_login_role, login_user, register_user
from backend.app.modules.consent.service import grant_consent, list_audit_logs, list_consents, revoke_consent
from backend.app.modules.health_passport.service import export_fhir_r4_bundle, get_passport_records
from backend.app.modules.healthtwin.service import (
    forecast_patient_vitals,
    get_or_update_twin,
    get_twin_history,
    import_wearable_batch,
    record_observation_and_sync,
    simulate_what_if,
)
from backend.app.modules.hospital.service import (
    get_queue_status,
    join_queue,
    optimize_staffing,
    predict_stage_duration,
    simulate_queue,
    update_queue_token,
)
from backend.app.modules.patients.service import delete_user_added_data, list_patients
from backend.app.modules.rag.service import (
    list_patient_documents,
    query_patient_rag,
    save_uploaded_pdf,
    seed_sample_report_for_patient,
    summarize_patient_document,
    verify_document_labs,
)
from backend.app.modules.rural_health.service import list_schemes, match_government_schemes, search_nearby_facilities
from backend.app.modules.super_admin.service import (
    get_platform_overview,
    list_manual_review_facilities,
    list_users,
    run_rag_evaluation,
    update_facility_category,
    update_user_role,
)
from backend.app.schemas.common import (
    ConsentInput,
    FacilityCategoryUpdate,
    LoginInput,
    ObservationInput,
    OptimizeInput,
    QuestionInput,
    QueueJoinInput,
    QueuePredictInput,
    QueueStatusUpdate,
    RegisterInput,
    RoleUpdateInput,
    SchemeProfileInput,
    SimInput,
    VerifyLabsInput,
    WearableImportInput,
    WhatIfInput,
)

from backend.app.api.v1.admin import router as admin_router
from backend.app.api.v1.care import router as care_router
from backend.app.api.v1.doctor import router as doctor_router
from backend.app.api.v1.patient import router as patient_router
from backend.app.core.firebase_identity import verified_identity, workspace_user

router = APIRouter()
router.include_router(care_router)
router.include_router(admin_router)
router.include_router(doctor_router)
router.include_router(patient_router)


def demo_only():
    if not DEMO_MODE:
        raise HTTPException(404, "Unavailable")


def operations_only(user=Depends(get_optional_user)):
    if not DEMO_MODE and (not user or user["role"] != "admin" or not user.get("hospital_id")):
        raise HTTPException(403, "Hospital workspace required")


@router.post("/auth/session")
def auth_session(authorization: str = Header(default="")):
    if DEMO_MODE or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Sign-in required")
    return workspace_user(verified_identity(authorization[7:]), provision=True)



@router.get("/health", tags=["System"])
def health():
    db.command("ping")
    if not DEMO_MODE:
        return {"status": "ok"}
    collections = sorted(db.list_collection_names())
    artifacts = sorted(p.name for p in ARTIFACTS_DIR.glob("*")) if ARTIFACTS_DIR.exists() else []
    return {
        "status": "ok",
        "mode": "complete multi-portal research ecosystem",
        "database": MONGO_DB,
        "collections_count": len(collections),
        "collections": collections,
        "artifacts": artifacts,
    }


@router.get("/metrics", tags=["System"])
def metrics(user=Depends(require_super_admin)):
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(ARTIFACTS_DIR.glob("*.json"))}


# Auth & Privacy
@router.post("/auth/register", tags=["Auth & Privacy"])
def auth_register(body: RegisterInput):
    demo_only()
    return register_user(body)


@router.post("/auth/login", tags=["Auth & Privacy"])
def auth_login(body: LoginInput):
    demo_only()
    return login_user(body)


@router.post("/auth/demo/{role}", tags=["Auth & Privacy"])
def auth_demo(role: Literal["patient", "doctor", "admin", "super_admin"], patient_id: Optional[str] = None):
    demo_only()
    return demo_login_role(role, patient_id=patient_id)


@router.get("/auth/me", tags=["Auth & Privacy"])
def auth_me(user: dict = Depends(require_user)):
    return user


@router.get("/auth/invite/{token}", tags=["Auth & Privacy"])
def auth_verify_invite(token: str):
    from backend.app.modules.admin.service import verify_invite_token
    return verify_invite_token(token)


@router.post("/auth/invite/{token}/complete", tags=["Auth & Privacy"])
def auth_complete_invite(token: str, method: str = "google"):
    from backend.app.modules.admin.service import complete_invite_activation
    return complete_invite_activation(token, method=method)


@router.post("/consents", tags=["Auth & Privacy"])
def create_consent(body: ConsentInput, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, body.patient_id, action="grant_consent")
    return grant_consent(body, user)


@router.get("/consents/{pid}", tags=["Auth & Privacy"])
def get_consents(pid: str, user=Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="read_consents")
    return list_consents(pid)


@router.delete("/consents/{consent_id}", tags=["Auth & Privacy"])
def delete_consent(consent_id: str, user: Optional[dict] = Depends(get_optional_user)):
    if not DEMO_MODE and (not user or user["role"] != "patient"):
        raise HTTPException(403, "Patient workspace required")
    return revoke_consent(consent_id, user)


@router.get("/audit-logs", tags=["Auth & Privacy"])
def get_audit_logs(limit: int = Query(default=40, ge=1, le=200), user=Depends(require_super_admin)):
    return list_audit_logs(limit=limit)


# Patients & HealthTwin
@router.get("/patients", tags=["HealthTwin"])
def get_patients(limit: int = Query(default=100, ge=1, le=500), user=Depends(get_optional_user)):
    if DEMO_MODE:
        return list_patients(limit=limit)
    if not user:
        raise HTTPException(401, "Sign-in required")
    query = {"Id": user.get("patient_id")}
    if user["role"] == "doctor":
        consented = db.consents.distinct("patient_id", {"active": True, **doctor_consent_filter(user)})
        assigned = db.appointment_slots.distinct("patient_id", {
            "doctor_id": user["sub"], "hospital_id": user.get("hospital_id"),
            "status": {"$in": ["booked", "checked_in", "in_consultation", "completed"]},
        })
        query = {"Id": {"$in": list(set(consented) & set(assigned))}}
    elif user["role"] != "patient":
        raise HTTPException(403, "Clinical workspace required")
    return list(db.patients.find(query, {"_id": 0, "Id": 1, "GENDER": 1, "BIRTHDATE": 1}).limit(limit))



@router.delete("/patients/{pid}/user-data", tags=["Auth & Privacy"])
def remove_user_data(pid: str, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="delete_personal_data")
    return delete_user_added_data(pid, user)


@router.get("/twin/{pid}", tags=["HealthTwin"])
def twin(pid: str, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="read_twin")
    return get_or_update_twin(pid)


@router.get("/twin/{pid}/history", tags=["HealthTwin"])
def twin_history(pid: str, limit: int = Query(default=15, ge=1, le=50), user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="read_twin_history")
    return get_twin_history(pid, limit=limit)


@router.get("/twin/{pid}/forecast", tags=["HealthTwin"])
def twin_forecast(pid: str, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="read_twin_forecast")
    return forecast_patient_vitals(pid)


@router.post("/twin/{pid}/simulate", tags=["HealthTwin"])
def twin_simulate(pid: str, body: WhatIfInput, user: Optional[dict] = Depends(get_optional_user)):
    demo_only()
    assert_patient_access(db, user, pid, action="simulate_twin")
    return simulate_what_if(pid, body)


MANUAL_MEASUREMENTS = {
    "8480-6": ("mmHg", 40, 300),
    "8462-4": ("mmHg", 20, 200),
    "8867-4": ("bpm", 20, 300),
    "39156-5": ("kg/m²", 8, 100),
    "2339-0": ("mg/dL", 10, 1000),
    "4548-4": ("%", 1, 30),
    "2708-6": ("%", 1, 100),
    "29463-7": ("kg", 1, 500),
}


@router.post("/observations", tags=["HealthTwin"])
def add_observation(body: ObservationInput, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, body.patient_id, action="add_observation")
    if not DEMO_MODE:
        rule = MANUAL_MEASUREMENTS.get(body.code)
        if not rule or not rule[1] <= body.value <= rule[2]:
            raise HTTPException(422, "Check the measurement and its units")
        body = body.model_copy(update={"source": "user_app", "units": rule[0]})
    return record_observation_and_sync(body)


@router.post("/wearables/import", tags=["HealthTwin"])
def wearables_import(body: WearableImportInput, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, body.patient_id, action="import_wearables")
    return import_wearable_batch(body)


@router.post("/wearables/{pid}/import-sample", tags=["HealthTwin"])
def wearables_import_sample(pid: str, user: Optional[dict] = Depends(get_optional_user)):
    demo_only()
    assert_patient_access(db, user, pid, action="import_wearables_sample")
    sample_path = ROOT_DIR / "datasets" / "wearables" / "sample_wearable_7d.json"
    if not sample_path.exists():
        raise HTTPException(status_code=404, detail="Sample wearable dataset not found")
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    return import_wearable_batch(WearableImportInput(patient_id=pid, device=payload["device"], records=payload["records"]))


# Health Passport & RAG
@router.get("/passport/{pid}", tags=["Health Passport & RAG"])
def passport(pid: str, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="read_passport")
    return get_passport_records(pid)


@router.get("/passport/{pid}/fhir", tags=["Health Passport & RAG"])
def passport_fhir(pid: str, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="export_fhir")
    return export_fhir_r4_bundle(pid)


@router.post("/documents/{pid}", tags=["Health Passport & RAG"])
async def upload_document(pid: str, file: UploadFile = File(...), user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="upload_document")
    raw = await file.read(10_000_001)
    if len(raw) > 10_000_000:
        raise HTTPException(status_code=413, detail="PDF too large (max 10 MB)")
    return save_uploaded_pdf(pid, file.filename or "report.pdf", raw)


@router.post("/documents/{pid}/seed-sample", tags=["Health Passport & RAG"])
def seed_sample_document(pid: str, user: Optional[dict] = Depends(get_optional_user)):
    demo_only()
    assert_patient_access(db, user, pid, action="seed_sample_document")
    return seed_sample_report_for_patient(pid)


@router.patch("/documents/{doc_id}/verify", tags=["Health Passport & RAG"])
def verify_labs(doc_id: str, body: VerifyLabsInput, user: Optional[dict] = Depends(get_optional_user)):
    doc = db.documents.find_one({"id": doc_id}, {"_id": 0, "original_pdf": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not DEMO_MODE and (not user or user["role"] != "doctor"):
        raise HTTPException(403, "Doctor workspace required")
    assert_patient_access(db, user, doc["patient"], action="verify_labs")
    result = verify_document_labs(doc_id, body.verified, user)
    get_or_update_twin(doc["patient"])
    return result


@router.get("/documents/{doc_id}/original", tags=["Health Passport & RAG"])
def document_original(doc_id: str, user: Optional[dict] = Depends(get_optional_user)):
    doc = db.documents.find_one({"id": doc_id}, {"patient": 1, "original_pdf": 1})
    if not doc or not doc.get("original_pdf"):
        raise HTTPException(404, "Original report unavailable")
    assert_patient_access(db, user, doc["patient"], action="view_original")
    return Response(doc["original_pdf"], media_type="application/pdf", headers={
        "Content-Disposition": 'attachment; filename="health-report.pdf"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/documents/{pid}", tags=["Health Passport & RAG"])
def list_documents(pid: str, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="list_documents")
    return list_patient_documents(pid)


@router.post("/documents/{doc_id}/summarize", tags=["Health Passport & RAG"])
def summarize_doc(
    doc_id: str,
    language: Literal["en", "te", "both"] = "both",
    user: Optional[dict] = Depends(get_optional_user),
):
    doc = db.documents.find_one({"id": doc_id}, {"_id": 0, "original_pdf": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    assert_patient_access(db, user, doc["patient"], action="summarize_document")
    return summarize_patient_document(doc, language=language)


@router.post("/rag/{pid}", tags=["Health Passport & RAG"])
def rag(pid: str, q: QuestionInput, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, pid, action="query_rag")
    return query_patient_rag(pid, q.question)


# Rural Healthcare
@router.get("/facilities", tags=["Rural Healthcare"])
def facilities(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    category: str = Query(default="hospital"),
    exclude_manual_review: bool = Query(default=True),
    named_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
):
    return search_nearby_facilities(lat, lon, category, exclude_manual_review, named_only, limit)


@router.get("/schemes", tags=["Rural Healthcare"])
def schemes(state: Optional[str] = None, category: Optional[str] = None):
    return list_schemes(state=state, category=category)


@router.post("/schemes/match", tags=["Rural Healthcare"])
def match_schemes(profile: SchemeProfileInput):
    return match_government_schemes(profile.model_dump())


# Smart Hospital
@router.post("/hospital/predict", tags=["Smart Hospital"])
def predict(q: QueuePredictInput, _=Depends(operations_only)):
    return predict_stage_duration(q)


@router.post("/hospital/queue/join", tags=["Smart Hospital"])
def hospital_queue_join(body: QueueJoinInput):
    demo_only()
    return join_queue(body)


@router.get("/hospital/queue/status", tags=["Smart Hospital"])
def hospital_queue_status(department: Optional[str] = None):
    demo_only()
    return get_queue_status(department=department)


@router.patch("/hospital/queue/{token}", tags=["Smart Hospital"])
def hospital_queue_update(token: str, body: QueueStatusUpdate):
    demo_only()
    return update_queue_token(token, body.status)


@router.post("/hospital/simulate", tags=["Smart Hospital"])
def hospital_simulate(q: SimInput, _=Depends(operations_only)):
    return simulate_queue(q.arrivals, q.doctors, q.service, q.emergency_share)


@router.post("/hospital/optimize", tags=["Smart Hospital"])
def optimize(body: OptimizeInput, _=Depends(operations_only)):
    return optimize_staffing(
        body.arrivals,
        body.service,
        body.emergency_share,
        body.target_emerg_wait_min,
        body.target_p95_wait_min,
    )


# Super Admin Platform Governance
@router.get("/super-admin/overview", tags=["Super Admin"])
def super_admin_overview(actor: Optional[dict] = Depends(require_super_admin)):
    return get_platform_overview()


@router.get("/super-admin/users", tags=["Super Admin"])
def super_admin_users(actor: Optional[dict] = Depends(require_super_admin)):
    return list_users()


@router.patch("/super-admin/users/{user_id}/role", tags=["Super Admin"])
def super_admin_update_role(
    user_id: str,
    body: RoleUpdateInput,
    actor: Optional[dict] = Depends(require_super_admin),
):
    demo_only()
    return update_user_role(user_id, body.role, actor)


@router.get("/super-admin/facilities/manual-review", tags=["Super Admin"])
def super_admin_manual_review(
    limit: int = Query(default=25, ge=1, le=100),
    actor: Optional[dict] = Depends(require_super_admin),
):
    return list_manual_review_facilities(limit=limit)


@router.patch("/super-admin/facilities/{source_id}/category", tags=["Super Admin"])
def super_admin_review_facility(
    source_id: str,
    body: FacilityCategoryUpdate,
    actor: Optional[dict] = Depends(require_super_admin),
):
    return update_facility_category(source_id, body.cleaned_category, actor)


@router.post("/super-admin/rag/evaluate", tags=["Super Admin"])
def super_admin_rag_eval(actor: Optional[dict] = Depends(require_super_admin)):
    return run_rag_evaluation(actor)
