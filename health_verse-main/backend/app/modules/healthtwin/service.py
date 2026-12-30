"""HealthTwin service: longitudinal state, calibrated risk, SHAP, trend forecast, what-if simulation, sync."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from functools import lru_cache
from typing import Optional

import joblib
import numpy as np
import pandas as pd

from backend.app.core.config import ARTIFACTS_DIR, DEMO_MODE, ROOT_DIR
from backend.app.core.database import db
from backend.app.repositories.mongo_repo import clean, get_patient_or_404
from backend.app.modules.health_passport.service import verified_report_observations
from backend.app.schemas.common import ObservationInput, WearableImportInput, WhatIfInput
from ml.healthtwin.causal_simulation import estimate_lifestyle_causal_adjustment
from ml.healthtwin.explainability import explain_prediction
from ml.healthtwin.feature_engineering import FEATURES, OBS_CODES, PRIOR_COND_CODES, SMOKING_CODE, SMOKING_MAP, TARGETS
from ml.healthtwin.forecasting import FORECAST_FEATURES, FORECAST_VITALS


@lru_cache(maxsize=16)
def load_bundle(name: str):
    path = ARTIFACTS_DIR / f"{name}.joblib"
    return joblib.load(path) if path.exists() else None


def compute_patient_state(pid: str) -> tuple[dict, str, int]:
    p = get_patient_or_404(pid)
    latest_enc = db.encounters.find_one({"PATIENT": pid}, sort=[("START", -1)])
    t = pd.to_datetime(latest_enc["START"], utc=True) if latest_enc and DEMO_MODE else pd.Timestamp.now(tz="UTC")
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    bdate = pd.to_datetime(p.get("BIRTHDATE"), utc=True, errors="coerce")

    t_iso = t.isoformat()
    t_5y_iso = (t - pd.Timedelta(days=5 * 365)).isoformat()

    state: dict[str, Optional[float]] = {
        "age": round(float((t - bdate).days / 365.25), 2) if pd.notna(bdate) else None,
        "female": {"F": 1.0, "M": 0.0}.get(p.get("GENDER")),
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

    verified_labs = verified_report_observations(pid)
    n_missing_core = 0
    for code, name in {**OBS_CODES, **({} if DEMO_MODE else {"2708-6": "spo2"})}.items():
        obs_docs = clean(
            db.observations.find(
                {"PATIENT": pid, "CODE": code, "DATE": {"$lte": t_iso}},
                {"_id": 0, "DATE": 1, "VALUE": 1},
            ).sort("DATE", 1)
        )
        parsed = []
        for d in [*obs_docs, *(lab for lab in verified_labs if lab["CODE"] == code)]:
            try:
                parsed.append((pd.to_datetime(d["DATE"], utc=True), float(d["VALUE"])))
            except (TypeError, ValueError):
                continue

        parsed.sort()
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

    return state, t_iso, n_missing_core


def score_twin_risks(pid: str, state: dict, n_missing_core: int) -> dict[str, dict]:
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
        if (state.get("age") or 0) < 18 or n_missing_core >= 3:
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
            "top_drivers": explain_prediction(bundle, X_row),
            "status": (
                "Experimental estimate (caution: out-of-range features)"
                if ood_flags
                else "Experimental calibrated 5-year estimate"
            ),
        }

    risks["hypertension"] = {
        "status": "Abstained: 282/302 Synthea Hypertension diagnoses occur at age 18.09-18.15; adult-onset model requires expanded dataset"
    }
    return risks


def get_or_update_twin(pid: str) -> dict:
    state, t_iso, n_missing_core = compute_patient_state(pid)
    risks = score_twin_risks(pid, state, n_missing_core) if DEMO_MODE else {}
    latest = db.twin_states.find_one({"patient": pid}, {"_id": 0}, sort=[("created_at", -1)])
    if latest and latest.get("state") == state and latest.get("risks") == risks:
        return latest
    version = str(uuid.uuid4())
    result = {
        "patient": pid,
        "version": version,
        "as_of": t_iso,
        "state": state,
        "risks": risks,
        "notice": "Synthetic longitudinal research prototype only; not clinical advice or diagnosis.",
    }
    db.twin_states.insert_one({**result, "created_at": datetime.now(timezone.utc).isoformat()})
    return result


def get_twin_history(pid: str, limit: int = 15) -> list[dict]:
    get_patient_or_404(pid)
    return clean(db.twin_states.find({"patient": pid}, {"_id": 0}).sort("created_at", -1).limit(limit))


def forecast_patient_vitals(pid: str) -> dict:
    p = get_patient_or_404(pid)
    bdate = pd.to_datetime(p.get("BIRTHDATE"), utc=True, errors="coerce")
    verified_labs = verified_report_observations(pid)

    f_path = ARTIFACTS_DIR / "forecast_models.joblib"
    bundles = joblib.load(f_path) if DEMO_MODE and f_path.exists() else {}
    forecasts: dict[str, dict] = {}

    for code, vname in FORECAST_VITALS.items():
        obs_docs = clean(
            db.observations.find({"PATIENT": pid, "CODE": code}, {"_id": 0, "DATE": 1, "VALUE": 1}).sort("DATE", 1)
        )
        pts = []
        for d in [*obs_docs, *(lab for lab in verified_labs if lab["CODE"] == code and lab["DATE_KIND"] == "measurement")]:
            try:
                pts.append((pd.to_datetime(d["DATE"], utc=True), float(d["VALUE"])))
            except (TypeError, ValueError):
                continue

        pts.sort()
        history = [{"date": str(dt)[:10], "value": round(v, 2)} for dt, v in pts[-12:]]
        if not DEMO_MODE:
            forecasts[vname] = {"status": "Recorded measurements" if history else "No readings recorded", "history": history}
            continue
        if len(pts) < 3 or vname not in bundles:
            forecasts[vname] = {"status": "Abstained: fewer than 3 historical observations or model untrained", "history": history}
            continue

        last_dt, last_val = pts[-1]
        prev_dt, prev_val = pts[-2]
        age = (last_dt - bdate).days / 365.25
        if age < 18:
            forecasts[vname] = {"status": "Abstained: pediatric age < 18", "history": history}
            continue

        dt_prev = max((last_dt - prev_dt).days / 365.25, 0.05)
        delta_yr = float(np.clip((last_val - prev_val) / dt_prev, -50.0, 50.0))
        hist_mean = float(np.mean([v for _, v in pts]))

        b = bundles[vname]
        horizons = []
        for days in [90, 180, 365]:
            x = pd.DataFrame(
                [
                    {
                        "last_val": last_val,
                        "prev_val": prev_val,
                        "delta_per_year": delta_yr,
                        "hist_mean": hist_mean,
                        "age": age + days / 365.25,
                        "horizon_years": days / 365.25,
                    }
                ],
                columns=FORECAST_FEATURES,
            )
            pred = float(b["model"].predict(x)[0])
            band = 1.96 * b["test_mae"]
            horizons.append(
                {"days_ahead": days, "predicted": round(pred, 2), "ci_low": round(pred - band, 2), "ci_high": round(pred + band, 2)}
            )
        forecasts[vname] = {"status": "Experimental Ridge lag forecast", "test_mae": b["test_mae"], "history": history, "projections": horizons}

    return {"patient": pid, "forecasts": forecasts, "notice": "Experimental trend projection; not clinical prognosis."}


def simulate_what_if(pid: str, body: WhatIfInput) -> dict:
    base_state, _, n_missing_core = compute_patient_state(pid)
    base_risks = score_twin_risks(pid, base_state, n_missing_core)

    sim_state = dict(base_state)
    for field in ["bmi", "sbp", "dbp", "hr", "smoking"]:
        val = getattr(body, field)
        if val is not None:
            sim_state[field] = val
            if field in {"bmi", "sbp"}:
                sim_state[f"{field}_mean5y"] = val

    if body.mode == "predictive":
        sim_risks = score_twin_risks(pid, sim_state, n_missing_core)
        comparison = {}
        for k in base_risks:
            b_p = base_risks[k].get("probability_5y")
            s_p = sim_risks[k].get("probability_5y")
            comparison[k] = {
                "baseline_prob": b_p,
                "scenario_prob": s_p,
                "delta": round(s_p - b_p, 4) if (b_p is not None and s_p is not None) else None,
                "status": sim_risks[k]["status"],
            }
        note = "Predictive scenario recalculation under modified inputs — correlation only, not a causal intervention claim."
    else:
        delta_bmi = (sim_state.get("bmi") or 25.0) - (base_state.get("bmi") or 25.0)
        delta_sbp = (sim_state.get("sbp") or 120.0) - (base_state.get("sbp") or 120.0)
        delta_smk = (sim_state.get("smoking") or 0.0) - (base_state.get("smoking") or 0.0)
        comparison = {}
        for k, b_info in base_risks.items():
            b_p = b_info.get("probability_5y")
            if b_p is None:
                comparison[k] = {"baseline_prob": None, "scenario_prob": None, "status": b_info["status"]}
                continue
            est = estimate_lifestyle_causal_adjustment(b_p, delta_bmi, delta_sbp, delta_smk)
            comparison[k] = {
                "baseline_prob": b_p,
                "scenario_prob": est["estimated_probability"],
                "delta": est["ate_risk_difference"],
                "uncertainty_interval": est["uncertainty_interval"],
                "assumptions": est["assumptions"],
                "status": "Experimental causal sensitivity estimate (stated assumptions)",
            }
        note = "Causal research mode: assumption-explicit sensitivity estimate verified on synthetic DoWhy cohort; not clinical guidance."

    sim_id = str(uuid.uuid4())
    record = {
        "simulation_id": sim_id,
        "patient": pid,
        "mode": body.mode,
        "baseline_inputs": {k: base_state.get(k) for k in ["bmi", "sbp", "dbp", "hr", "smoking"]},
        "scenario_inputs": {k: sim_state.get(k) for k in ["bmi", "sbp", "dbp", "hr", "smoking"]},
        "comparison": comparison,
        "notice": note,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db.simulation_results.insert_one({**record})
    return record


def record_observation_and_sync(body: ObservationInput) -> dict:
    get_patient_or_404(body.patient_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    desc = OBS_CODES.get(body.code, body.code)
    db.observations.insert_one(
        {
            "DATE": now_iso,
            "PATIENT": body.patient_id,
            "ENCOUNTER": f"app-{uuid.uuid4().hex[:8]}",
            "CATEGORY": "vital-signs" if body.code in {"8480-6", "8462-4", "8867-4", "39156-5"} else "laboratory",
            "CODE": body.code,
            "DESCRIPTION": desc,
            "VALUE": str(body.value),
            "UNITS": body.units,
            "TYPE": "numeric",
            "SOURCE": "user_app",
            "ORIGIN": body.source,
        }
    )
    updated = get_or_update_twin(body.patient_id)
    return {"observation_recorded": True, "twin_version": updated["version"], "updated_twin": updated}


def import_wearable_batch(body: WearableImportInput) -> dict:
    get_patient_or_404(body.patient_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    docs = [
        {
            "patient": body.patient_id,
            "device": body.device,
            "date": r.date,
            "daily_steps": r.daily_steps,
            "sleep_hours": r.sleep_hours,
            "resting_hr": r.resting_hr,
            "imported_at": now_iso,
        }
        for r in body.records
    ]
    db.wearable_measurements.insert_many(docs)

    latest = body.records[-1]
    mean_steps = round(sum(r.daily_steps for r in body.records) / len(body.records), 1)
    mean_sleep = round(sum(r.sleep_hours for r in body.records) / len(body.records), 2)
    mean_hr = round(sum(r.resting_hr for r in body.records) / len(body.records), 1)

    # Sync latest resting HR into HealthTwin observations & resynchronize
    db.observations.insert_one(
        {
            "DATE": now_iso,
            "PATIENT": body.patient_id,
            "ENCOUNTER": f"wear-{uuid.uuid4().hex[:8]}",
            "CATEGORY": "vital-signs",
            "CODE": "8867-4",
            "DESCRIPTION": "hr",
            "VALUE": str(latest.resting_hr),
            "UNITS": "/min",
            "TYPE": "numeric",
            "SOURCE": "user_app",
            "ORIGIN": "wearable_sync",
        }
    )
    updated = get_or_update_twin(body.patient_id)
    updated["lifestyle_state"] = {
        "device": body.device,
        "days_synced": len(body.records),
        "mean_daily_steps": mean_steps,
        "mean_sleep_hours": mean_sleep,
        "mean_resting_hr": mean_hr,
        "latest_date": latest.date,
    }
    return {
        "imported_records": len(body.records),
        "lifestyle_state": updated["lifestyle_state"],
        "updated_twin": updated,
    }
