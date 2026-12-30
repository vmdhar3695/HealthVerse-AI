"""Super Admin platform governance: user roles, facility quality review, model registry, and RAG evaluation."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from fastapi import HTTPException

from backend.app.core.config import ARTIFACTS_DIR, MONGO_DB
from backend.app.core.database import db
from backend.app.core.security import log_audit
from backend.app.repositories.mongo_repo import clean
from ml.rag.evaluate_rag import evaluate_synthetic_rag


def get_platform_overview() -> dict:
    collections = {name: db[name].estimated_document_count() for name in sorted(db.list_collection_names())}
    users_by_role = {}
    for u in db.users.find({}, {"role": 1}):
        r = u.get("role", "unknown")
        users_by_role[r] = users_by_role.get(r, 0) + 1

    manual_review_count = db.facilities.count_documents({"properties.cleaned_category": "manual_review"})
    active_consents = db.consents.count_documents({"active": True})
    denied_audits = db.audit_logs.count_documents({"status": "denied"})

    metrics = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(ARTIFACTS_DIR.glob("*.json"))}
    return {
        "database": MONGO_DB,
        "collections": collections,
        "users_by_role": users_by_role,
        "manual_review_facilities": manual_review_count,
        "active_consents": active_consents,
        "denied_access_events": denied_audits,
        "model_artifacts": sorted(p.name for p in ARTIFACTS_DIR.glob("*.joblib")),
        "metrics_summary": metrics,
    }


def list_users() -> list[dict]:
    return clean(db.users.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", -1).limit(100))


def update_user_role(user_id: str, new_role: str, actor: dict | None) -> dict:
    res = db.users.update_one(
        {"id": user_id},
        {"$set": {"role": new_role, "updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    log_audit(db, actor, "update_user_role", "user", user_id, details=f"role={new_role}")
    return {"id": user_id, "role": new_role}


def list_manual_review_facilities(limit: int = 25) -> list[dict]:
    return clean(
        db.facilities.find({"properties.cleaned_category": "manual_review"}, {"_id": 0}).limit(limit)
    )


def update_facility_category(source_id: str, cleaned_category: str, actor: dict | None) -> dict:
    res = db.facilities.update_one(
        {"source_id": source_id},
        {"$set": {"properties.cleaned_category": cleaned_category, "properties.reviewed_at": datetime.now(timezone.utc).isoformat()}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Facility not found")
    log_audit(db, actor, "review_facility", "facility", source_id, details=f"category={cleaned_category}")
    return {"source_id": source_id, "cleaned_category": cleaned_category}


def run_rag_evaluation(actor: dict | None) -> dict:
    res = evaluate_synthetic_rag()
    log_audit(db, actor, "run_rag_eval", "rag_pipeline", "synthetic_reports")
    return res
