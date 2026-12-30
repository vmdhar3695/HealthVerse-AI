"""Smart Hospital Management service: duration prediction, live queue tokens, SimPy & staffing optimization."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import joblib
import pandas as pd
from fastapi import HTTPException

from backend.app.core.config import ARTIFACTS_DIR
from backend.app.core.database import db
from backend.app.repositories.mongo_repo import clean
from backend.app.schemas.common import QueueJoinInput, QueuePredictInput
from ml.hospital.optimize_resources import optimize_doctor_allocation
from ml.hospital.queue_simulation import run_queue_simulation


def predict_stage_duration(q: QueuePredictInput) -> dict:
    path = ARTIFACTS_DIR / "hospital.joblib"
    if not path.exists():
        raise HTTPException(status_code=503, detail="Train hospital model first")
    model, cols = joblib.load(path)
    if f"stage_{q.stage}" not in cols:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown stage; valid stages: {[c[6:] for c in cols if c.startswith('stage_')]}",
        )
    x = pd.DataFrame([{"type": q.patient_type, "queue": q.queue, f"stage_{q.stage}": 1}]).reindex(
        columns=cols, fill_value=0
    )
    return {
        "stage": q.stage,
        "duration_minutes": round(float(model.predict(x)[0]), 2),
        "target": "arrival-to-exit duration, not pure waiting time",
    }


def join_queue(body: QueueJoinInput) -> dict:
    current_waiting = db.queue_entries.count_documents({"department": body.department, "status": "waiting"})
    est_duration = None
    path = ARTIFACTS_DIR / "hospital.joblib"
    if path.exists():
        model, cols = joblib.load(path)
        if f"stage_{body.stage}" in cols:
            x = pd.DataFrame([{"type": body.patient_type, "queue": current_waiting, f"stage_{body.stage}": 1}]).reindex(
                columns=cols, fill_value=0
            )
            est_duration = round(float(model.predict(x)[0]), 2)

    token = f"HV-{uuid.uuid4().hex[:6].upper()}"
    entry = {
        "token": token,
        "department": body.department,
        "stage": body.stage,
        "patient_type": body.patient_type,
        "acuity": body.acuity,
        "priority_rank": 0 if body.acuity == "emergency" else (1 if body.acuity == "urgent" else 2),
        "staff_confirmed": body.staff_confirmed,
        "queue_ahead": current_waiting,
        "estimated_stage_duration_min": est_duration,
        "status": "waiting",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db.queue_entries.insert_one(entry)
    entry.pop("_id", None)
    return entry


def get_queue_status(department: str | None = None) -> dict:
    q = {"department": department} if department else {}
    entries = clean(
        db.queue_entries.find(q, {"_id": 0}).sort([("status", -1), ("priority_rank", 1), ("created_at", 1)]).limit(50)
    )
    waiting = [e for e in entries if e.get("status") == "waiting"]
    return {
        "waiting_count": len(waiting),
        "emergency_waiting": sum(1 for e in waiting if e.get("acuity") == "emergency"),
        "entries": entries,
    }


def update_queue_token(token: str, status: str) -> dict:
    res = db.queue_entries.update_one(
        {"token": token},
        {"$set": {"status": status, "updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Queue token not found")
    return {"token": token, "status": status}


def simulate_queue(arrivals: int, doctors: int, service: int, emergency_share: float) -> dict:
    fifo = run_queue_simulation(arrivals, doctors, service, emergency_share, prioritized=False)
    priority = run_queue_simulation(arrivals, doctors, service, emergency_share, prioritized=True)
    return {
        "fifo": fifo,
        "priority_triage": priority,
        "utilization_rho": round((arrivals / 60) / (doctors * (1 / service)), 3),
        "assumption": "Exponential arrivals and service, synthetic 200-patient SimPy simulation",
    }


def optimize_staffing(arrivals: int, service: int, emergency_share: float, target_emerg: float, target_p95: float) -> dict:
    return optimize_doctor_allocation(
        arrivals=arrivals,
        service=service,
        emergency_share=emergency_share,
        target_emerg_wait_min=target_emerg,
        target_p95_wait_min=target_p95,
    )
