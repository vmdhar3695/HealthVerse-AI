"""HealthVerse AI FastAPI Backend (Synthetic Research Prototype)."""

from __future__ import annotations

import io
import json
import os
import random
import statistics
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap
import simpy
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pymongo import MongoClient
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ml.train import FEATURES, OBS_CODES, OUT, PRIOR_COND_CODES, SMOKING_CODE, SMOKING_MAP, TARGETS

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "health_verse")
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]

app = FastAPI(
    title="HealthVerse AI — Synthetic Research API",
    description=(
        "Integrated healthcare decision-support research prototype combining Rural Healthcare "
        "Access, Digital Health Passport (extractive evidence search), HealthTwin longitudinal "
        "risk & SHAP explainability, and Smart Hospital Queue prediction/simulation."
    ),
    version="0.2.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

_client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
db = _client[MONGO_DB]


def clean(cursor) -> list[dict]:
    return list(cursor)


def get_patient(pid: str) -> dict:
    p = db.patients.find_one({"Id": pid}, {"_id": 0})
    if not p:
        raise HTTPException(status_code=404, detail="Synthetic patient not found")
    return p


@lru_cache(maxsize=16)
def load_bundle(name: str):
    path = OUT / f"{name}.joblib"
    if not path.exists():
        return None
    return joblib.load(path)


def _explain_prediction(bundle: dict, X_row: pd.DataFrame) -> list[dict]:
    """Compute top-5 feature attributions using SHAP (trees) or linear contributions."""
    pipe = bundle.get("explainer_pipeline")
    features = bundle["features"]
    if pipe is None:
        return []
    try:
        imputer = pipe.steps[0][1]
        X_imp = imputer.transform(X_row)
        estimator = pipe.steps[-1][1]
        model_name = bundle["model_name"]

        if model_name == "xgboost":
            explainer = shap.TreeExplainer(estimator)
            sv = explainer.shap_values(X_imp)
            vals = np.asarray(sv[1] if isinstance(sv, list) else sv)[0]
        elif model_name == "forest":
            explainer = shap.TreeExplainer(estimator)
            sv = explainer.shap_values(X_imp)
            arr = np.asarray(sv)
            if arr.ndim == 3:
                vals = arr[0, :, 1]
            elif isinstance(sv, list) and len(sv) > 1:
                vals = np.asarray(sv[1])[0]
            else:
                vals = arr[0]
        else:
            scaler = pipe.steps[1][1]
            X_sc = scaler.transform(X_imp)
            vals = (X_sc[0] * estimator.coef_[0])

        pairs = [
            {
                "feature": feat,
                "value": None if pd.isna(X_row[feat].iloc[0]) else round(float(X_row[feat].iloc[0]), 3),
                "contribution": round(float(val), 4),
            }
            for feat, val in zip(features, vals)
        ]
        pairs.sort(key=lambda d: abs(d["contribution"]), reverse=True)
        return pairs[:5]
    except Exception:
        return []


@app.get("/", tags=["System"])
def root():
    return {
        "name": "HealthVerse AI API",
        "mode": "synthetic research prototype",
        "swagger_ui": "/docs",
        "redoc": "/redoc",
        "openapi_json": "/openapi.json",
        "health": "/api/health",
    }


@app.get("/api/health", tags=["System"])
def health():
    db.command("ping")
    collections = sorted(db.list_collection_names())
    artifacts = sorted(p.name for p in OUT.glob("*")) if OUT.exists() else []
    return {
        "status": "ok",
        "mode": "synthetic local demo",
        "database": MONGO_DB,
        "collections_count": len(collections),
        "collections": collections,
        "artifacts": artifacts,
    }


@app.get("/api/patients", tags=["HealthTwin"])
def patients(limit: int = Query(default=100, ge=1, le=500)):
    return clean(db.patients.find({}, {"_id": 0, "Id": 1, "GENDER": 1, "BIRTHDATE": 1}).limit(limit))


@app.get("/api/passport/{pid}", tags=["Health Passport & RAG"])
def passport(pid: str):
    get_patient(pid)
    return {
        c: clean(
            db[c]
            .find({"PATIENT": pid}, {"_id": 0})
            .sort("DATE" if c == "observations" else "START", -1)
            .limit(100)
        )
        for c in ["observations", "conditions", "encounters", "medications"]
    }


@app.get("/api/twin/{pid}", tags=["HealthTwin"])
def twin(pid: str):
    p = get_patient(pid)
    latest_enc = db.encounters.find_one({"PATIENT": pid}, sort=[("START", -1)])
    t = pd.Timestamp(latest_enc["START"], tz="UTC") if latest_enc else pd.Timestamp.now(tz="UTC")
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    bdate = pd.Timestamp(p["BIRTHDATE"], tz="UTC")
    if bdate.tzinfo is None:
        bdate = bdate.tz_localize("UTC")

    t_iso = t.isoformat()
    t_5y_iso = (t - pd.Timedelta(days=5 * 365)).isoformat()

    state: dict[str, float | None] = {
        "age": round(float((t - bdate).days / 365.25), 2),
        "female": 1.0 if p.get("GENDER") == "F" else 0.0,
        "encounters_total": float(db.encounters.count_documents({"PATIENT": pid, "START": {"$lte": t_iso}})),
        "encounters_5y": float(
            db.encounters.count_documents({"PATIENT": pid, "START": {"$gte": t_5y_iso, "$lte": t_iso}})
        ),
        "medications_total": float(db.medications.count_documents({"PATIENT": pid, "START": {"$lte": t_iso}})),
    }

    smk_doc = db.observations.find_one(
        {"PATIENT": pid, "CODE": SMOKING_CODE, "DATE": {"$lte": t_iso}},
        sort=[("DATE", -1)],
    )
    state["smoking"] = SMOKING_MAP.get(smk_doc["VALUE"], None) if smk_doc else None

    n_missing_core = 0
    for code, name in OBS_CODES.items():
        obs_docs = clean(
            db.observations.find(
                {"PATIENT": pid, "CODE": code, "DATE": {"$lte": t_iso}},
                {"_id": 0, "DATE": 1, "VALUE": 1},
            ).sort("DATE", 1)
        )
        parsed = []
        for d in obs_docs:
            try:
                parsed.append((pd.Timestamp(d["DATE"], tz="UTC"), float(d["VALUE"])))
            except (TypeError, ValueError):
                continue

        if parsed:
            latest_val = parsed[-1][1]
            state[name] = round(latest_val, 3)
            if name in {"sbp", "bmi", "weight"}:
                cutoff = t - pd.Timedelta(days=5 * 365)
                win = [(dt, v) for dt, v in parsed if dt >= cutoff]
                if win:
                    vals = [v for _, v in win]
                    span_yr = (win[-1][0] - win[0][0]).days / 365.25
                    slope = (vals[-1] - vals[0]) / span_yr if span_yr >= 0.1 else 0.0
                    mean5 = float(np.mean(vals))
                else:
                    slope, mean5 = 0.0, latest_val
                if name in {"sbp", "bmi"}:
                    state[f"{name}_mean5y"] = round(mean5, 3)
                state[f"{name}_slope5y"] = round(float(slope), 4)
        else:
            state[name] = None
            if name in {"sbp", "bmi"}:
                state[f"{name}_mean5y"] = None
                state[f"{name}_slope5y"] = None
            elif name == "weight":
                state["weight_slope5y"] = None
            if name in {"sbp", "dbp", "bmi", "hr"}:
                n_missing_core += 1

    state["n_missing_core"] = float(n_missing_core)

    for pcode, pname in PRIOR_COND_CODES.items():
        has_prior = db.conditions.find_one({"PATIENT": pid, "CODE": pcode, "START": {"$lte": t_iso}})
        state[pname] = 1.0 if has_prior else 0.0

    X_row = pd.DataFrame([{f: state.get(f, np.nan) for f in FEATURES}], columns=FEATURES).astype(float)

    risks: dict[str, dict] = {}
    for target_name, codes in TARGETS.items():
        prevalent = db.conditions.find_one({"PATIENT": pid, "CODE": {"$in": codes}})
        bundle = load_bundle(target_name)
        if prevalent:
            risks[target_name] = {"status": "Recorded condition; incident-risk model not applicable"}
            continue
        if bundle is None:
            risks[target_name] = {"status": "Model not trained"}
            continue
        if (state["age"] or 0) < 18 or n_missing_core >= 3:
            risks[target_name] = {"status": "Abstained: insufficient core vitals or age < 18"}
            continue

        prob = float(bundle["calibrated_model"].predict_proba(X_row)[0, 1])
        ood_flags = []
        for feat, b in bundle.get("bounds", {}).items():
            val = state.get(feat)
            if val is not None and b["p01"] is not None and b["p99"] is not None:
                if val < b["p01"] or val > b["p99"]:
                    ood_flags.append(feat)

        risks[target_name] = {
            "probability_5y": round(prob, 4),
            "model": bundle["model_name"],
            "calibration_ece": bundle["metrics"]["ece_cal"],
            "validation_auroc": bundle["metrics"]["auroc"],
            "ood_features": ood_flags,
            "top_drivers": _explain_prediction(bundle, X_row),
            "status": (
                "Experimental estimate (caution: out-of-range features)"
                if ood_flags
                else "Experimental calibrated 5-year estimate"
            ),
        }

    risks["hypertension"] = {
        "status": "Abstained: 282/302 Synthea Hypertension diagnoses occur at age 18.09-18.15; adult-onset model requires expanded dataset"
    }

    result = {
        "patient": pid,
        "as_of": t_iso,
        "state": state,
        "risks": risks,
        "notice": "Synthetic longitudinal research prototype only; not clinical advice or diagnosis.",
    }
    db.twin_states.insert_one({**result, "version": str(uuid.uuid4()), "created_at": datetime.now(timezone.utc)})
    return result


@app.get("/api/facilities", tags=["Rural Healthcare"])
def facilities(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    category: str = Query(default="hospital"),
    exclude_manual_review: bool = Query(default=True),
    named_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
):
    query: dict = {}
    if category and category != "all":
        query["properties.cleaned_category"] = category
    elif exclude_manual_review:
        query["properties.cleaned_category"] = {"$ne": "manual_review"}
    if named_only:
        query["properties.name"] = {"$nin": [None, ""]}

    pipeline = [
        {
            "$geoNear": {
                "near": {"type": "Point", "coordinates": [lon, lat]},
                "distanceField": "distance_m",
                "spherical": True,
                "maxDistance": 100000,
                "query": query,
            }
        },
        {"$limit": limit},
        {"$project": {"_id": 0}},
    ]
    return clean(db.facilities.aggregate(pipeline))


@app.get("/api/schemes", tags=["Rural Healthcare"])
def schemes(state: str | None = None, category: str | None = None):
    query: dict = {}
    if category:
        query["category"] = {"$regex": category, "$options": "i"}
    rows = clean(db.schemes.find(query, {"_id": 0}))
    if state:
        st_lower = state.strip().lower()
        rows = [
            r
            for r in rows
            if st_lower in r.get("applicable_states", "").lower()
            or "all 28 states" in r.get("applicable_states", "").lower()
            or ("all states" in r.get("applicable_states", "").lower() and f"except {st_lower}" not in r.get("applicable_states", "").lower())
        ]
    return rows


@app.post("/api/documents/{pid}", tags=["Health Passport & RAG"])
async def upload(pid: str, file: UploadFile = File(...)):
    get_patient(pid)
    raw = await file.read(10_000_001)
    if len(raw) > 10_000_000:
        raise HTTPException(status_code=413, detail="PDF too large (max 10 MB)")
    try:
        pages = [p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages]
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid PDF")
    if not any(p.strip() for p in pages):
        raise HTTPException(status_code=422, detail="No extractable text; OCR required in Phase 2")
    ident = str(uuid.uuid4())
    db.documents.insert_one({"id": ident, "patient": pid, "name": file.filename, "pages": pages})
    return {"id": ident, "pages": len(pages)}


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)


@app.post("/api/rag/{pid}", tags=["Health Passport & RAG"])
def rag(pid: str, q: Question):
    get_patient(pid)
    chunks = [
        (d["name"], i + 1, p)
        for d in db.documents.find({"patient": pid})
        for i, p in enumerate(d["pages"])
        if p.strip()
    ]
    if not chunks:
        return {"answer": "No uploaded text evidence for this patient", "sources": []}
    try:
        matrix = TfidfVectorizer().fit_transform([x[2] for x in chunks] + [q.question])
        scores = cosine_similarity(matrix[-1], matrix[:-1])[0]
    except ValueError:
        return {"answer": "No searchable evidence", "sources": []}
    sources = [
        {
            "document": chunks[i][0],
            "page": chunks[i][1],
            "score": round(float(scores[i]), 4),
            "excerpt": chunks[i][2][:1800],
        }
        for i in scores.argsort()[-3:][::-1]
        if scores[i] > 0.05
    ]
    return {
        "answer": (
            "Extractive evidence only; no generated medical interpretation"
            if sources
            else "Insufficient evidence in uploaded documents"
        ),
        "sources": sources,
    }


class QueueInput(BaseModel):
    stage: str = "Triage"
    patient_type: int = Field(ge=1, le=4)
    queue: int = Field(ge=0, le=100)


@app.post("/api/hospital/predict", tags=["Smart Hospital"])
def predict(q: QueueInput):
    path = OUT / "hospital.joblib"
    if not path.exists():
        raise HTTPException(status_code=503, detail="Train hospital model first (python -m ml.train)")
    model, cols = joblib.load(path)
    if f"stage_{q.stage}" not in cols:
        raise HTTPException(status_code=400, detail=f"Unknown stage; valid stages: {[c[6:] for c in cols if c.startswith('stage_')]}")
    x = pd.DataFrame([{"type": q.patient_type, "queue": q.queue, f"stage_{q.stage}": 1}]).reindex(
        columns=cols, fill_value=0
    )
    return {
        "stage": q.stage,
        "duration_minutes": round(float(model.predict(x)[0]), 2),
        "target": "arrival-to-exit duration, not pure waiting time",
    }


class Sim(BaseModel):
    arrivals: int = Field(ge=1, le=60, default=12)
    doctors: int = Field(ge=1, le=10, default=3)
    service: int = Field(ge=1, le=60, default=12)
    emergency_share: float = Field(ge=0.0, le=0.5, default=0.15)


def _run_sim(arrivals: int, doctors: int, service: int, emergency_share: float, prioritized: bool) -> dict:
    rng = random.Random(42)
    env = simpy.Environment()
    resource = simpy.PriorityResource(env, capacity=doctors) if prioritized else simpy.Resource(env, capacity=doctors)
    all_waits: list[float] = []
    emerg_waits: list[float] = []
    routine_waits: list[float] = []

    def visit(is_emerg: bool):
        start = env.now
        req = resource.request(priority=0 if is_emerg else 1) if prioritized else resource.request()
        with req:
            yield req
            wait = env.now - start
            all_waits.append(wait)
            (emerg_waits if is_emerg else routine_waits).append(wait)
            yield env.timeout(rng.expovariate(1 / service))

    def arrivals_gen():
        for _ in range(200):
            yield env.timeout(rng.expovariate(arrivals / 60))
            env.process(visit(rng.random() < emergency_share))

    env.process(arrivals_gen())
    env.run()
    return {
        "mean_wait_minutes": round(statistics.mean(all_waits), 2),
        "emergency_mean_wait_minutes": round(statistics.mean(emerg_waits), 2) if emerg_waits else None,
        "routine_mean_wait_minutes": round(statistics.mean(routine_waits), 2) if routine_waits else None,
        "patients": len(all_waits),
    }


@app.post("/api/hospital/simulate", tags=["Smart Hospital"])
def simulate(q: Sim):
    fifo = _run_sim(q.arrivals, q.doctors, q.service, q.emergency_share, prioritized=False)
    priority = _run_sim(q.arrivals, q.doctors, q.service, q.emergency_share, prioritized=True)
    return {
        "fifo": fifo,
        "priority_triage": priority,
        "utilization_rho": round((q.arrivals / 60) / (q.doctors * (1 / q.service)), 3),
        "assumption": "exponential arrivals and service, synthetic 200-patient SimPy simulation",
    }


@app.get("/api/metrics", tags=["System"])
def metrics():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(OUT.glob("*metrics.json"))}
