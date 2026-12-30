"""API v1 router unifying all HealthVerse AI modules."""

from __future__ import annotations

import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from backend.app.core.config import ARTIFACTS_DIR, MONGO_DB
from backend.app.core.database import db
from backend.app.core.security import assert_patient_access, get_optional_user, require_user
from backend.app.modules.auth.service import demo_login_role, login_user, register_user
from backend.app.modules.consent.service import grant_consent, list_audit_logs, list_consents, revoke_consent
from backend.app.modules.health_passport.service import export_fhir_r4_bundle, get_passport_records
from backend.app.modules.healthtwin.service import (
    forecast_patient_vitals,
    get_or_update_twin,
    get_twin_history,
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
    summarize_patient_document,
)
from backend.app.modules.rural_health.service import list_schemes, match_government_schemes, search_nearby_facilities
from backend.app.schemas.common import (
    ConsentInput,
    LoginInput,
    ObservationInput,
    OptimizeInput,
    QuestionInput,
    QueueJoinInput,
    QueuePredictInput,
    QueueStatusUpdate,
    RegisterInput,
    SchemeProfileInput,
    SimInput,
    WhatIfInput,
)

router = APIRouter()


@router.get("/health", tags=["System"])
def health():
    db.command("ping")
    collections = sorted(db.list_collection_names())
    artifacts = sorted(p.name for p in ARTIFACTS_DIR.glob("*")) if ARTIFACTS_DIR.exists() else []
    return {
        "status": "ok",
        "mode": "phase 2 modular research ecosystem",
        "database": MONGO_DB,
        "collections_count": len(collections),
        "collections": collections,
        "artifacts": artifacts,
    }


@router.get("/metrics", tags=["System"])
def metrics():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(ARTIFACTS_DIR.glob("*.json"))}


# Auth & Privacy
@router.post("/auth/register", tags=["Auth & Privacy"])
def auth_register(body: RegisterInput):
    return register_user(body)


@router.post("/auth/login", tags=["Auth & Privacy"])
def auth_login(body: LoginInput):
    return login_user(body)


@router.post("/auth/demo/{role}", tags=["Auth & Privacy"])
def auth_demo(role: Literal["patient", "doctor", "admin"], patient_id: Optional[str] = None):
    return demo_login_role(role, patient_id=patient_id)


@router.get("/auth/me", tags=["Auth & Privacy"])
def auth_me(user: dict = Depends(require_user)):
    return user


@router.post("/consents", tags=["Auth & Privacy"])
def create_consent(body: ConsentInput, user: Optional[dict] = Depends(get_optional_user)):
    return grant_consent(body, user)


@router.get("/consents/{pid}", tags=["Auth & Privacy"])
def get_consents(pid: str):
    return list_consents(pid)


@router.delete("/consents/{consent_id}", tags=["Auth & Privacy"])
def delete_consent(consent_id: str, user: Optional[dict] = Depends(get_optional_user)):
    return revoke_consent(consent_id, user)


@router.get("/audit-logs", tags=["Auth & Privacy"])
def get_audit_logs(limit: int = Query(default=40, ge=1, le=200)):
    return list_audit_logs(limit=limit)


# Patients & HealthTwin
@router.get("/patients", tags=["HealthTwin"])
def get_patients(limit: int = Query(default=100, ge=1, le=500)):
    return list_patients(limit=limit)


@router.delete("/patients/{pid}/user-data", tags=["Auth & Privacy"])
def remove_user_data(pid: str, user: Optional[dict] = Depends(get_optional_user)):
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
    assert_patient_access(db, user, pid, action="simulate_twin")
    return simulate_what_if(pid, body)


@router.post("/observations", tags=["HealthTwin"])
def add_observation(body: ObservationInput, user: Optional[dict] = Depends(get_optional_user)):
    assert_patient_access(db, user, body.patient_id, action="add_observation")
    return record_observation_and_sync(body)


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
    doc = db.documents.find_one({"id": doc_id}, {"_id": 0})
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
def predict(q: QueuePredictInput):
    return predict_stage_duration(q)


@router.post("/hospital/queue/join", tags=["Smart Hospital"])
def hospital_queue_join(body: QueueJoinInput):
    return join_queue(body)


@router.get("/hospital/queue/status", tags=["Smart Hospital"])
def hospital_queue_status(department: Optional[str] = None):
    return get_queue_status(department=department)


@router.patch("/hospital/queue/{token}", tags=["Smart Hospital"])
def hospital_queue_update(token: str, body: QueueStatusUpdate):
    return update_queue_token(token, body.status)


@router.post("/hospital/simulate", tags=["Smart Hospital"])
def hospital_simulate(q: SimInput):
    return simulate_queue(q.arrivals, q.doctors, q.service, q.emergency_share)


@router.post("/hospital/optimize", tags=["Smart Hospital"])
def hospital_optimize(body: OptimizeInput):
    return optimize_staffing(
        body.arrivals,
        body.service,
        body.emergency_share,
        body.target_emerg_wait_min,
        body.target_p95_wait_min,
    )
