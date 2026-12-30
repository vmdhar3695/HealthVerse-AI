"""Unified E1-E7 research evaluation entrypoint including static vs longitudinal & abstention checks."""

from __future__ import annotations

import json
import numpy as np
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from ml.common.paths import ARTIFACTS_DIR, ROOT
from ml.healthtwin.build_cohort import build_longitudinal_cohort
from ml.healthtwin.calibration import model_candidates
from ml.healthtwin.causal_simulation import run_synthetic_causal_validation
from ml.healthtwin.feature_engineering import FEATURES, OBS_CODES
from ml.healthtwin.forecasting import train_forecast_models
from ml.healthtwin.train_cardiovascular import main as train_cvd
from ml.healthtwin.train_diabetes import main as train_diabetes
from ml.healthtwin.train_hypertension import main as train_hypertension
from ml.hospital.queue_simulation import run_queue_simulation
from ml.hospital.train_wait_time import train_hospital_duration_model
from ml.rag.evaluate_rag import evaluate_synthetic_rag


def evaluate_static_vs_longitudinal_and_abstention() -> dict:
    """Run targeted RQ1 (static vs longitudinal) & RQ3 (lab-missingness abstention) comparison on Diabetes & Prediabetes."""
    d = build_longitudinal_cohort()
    static_cols = ["age", "female", "smoking", "encounters_total", "medications_total", *OBS_CODES.values()]
    sgkf = StratifiedGroupKFold(n_splits=5)
    out: dict = {}

    for target in ["diabetes", "prediabetes"]:
        sub = d.dropna(subset=[target]).copy()
        y = sub[target].astype(int).to_numpy()
        groups = sub["patient"].to_numpy()
        entry: dict = {}

        for label, cols in [("static", static_cols), ("longitudinal", FEATURES)]:
            X = sub[cols].astype(float)
            oof = np.zeros(len(sub))
            base = model_candidates()["xgboost"]
            for tr, te in sgkf.split(X, y, groups):
                inner = StratifiedGroupKFold(n_splits=2)
                cal = CalibratedClassifierCV(clone(base), method="sigmoid", cv=list(inner.split(X.iloc[tr], y[tr], groups[tr])))
                cal.fit(X.iloc[tr], y[tr])
                oof[te] = cal.predict_proba(X.iloc[te])[:, 1]
            entry[label] = {
                "auroc": round(float(roc_auc_score(y, oof)), 4),
                "brier": round(float(brier_score_loss(y, oof)), 4),
            }
            if label == "longitudinal":
                has_lab = (sub["glucose"].notna() | sub["hba1c"].notna() | sub["chol_total"].notna()).to_numpy()
                if has_lab.sum() >= 30 and len(np.unique(y[has_lab])) > 1:
                    entry["abstention_require_prior_lab"] = {
                        "coverage": round(float(has_lab.mean()), 4),
                        "accepted_cases": int(has_lab.sum()),
                        "auroc": round(float(roc_auc_score(y[has_lab], oof[has_lab])), 4),
                        "brier": round(float(brier_score_loss(y[has_lab], oof[has_lab])), 4),
                    }
        out[target] = entry
    return out


def run_all(retrain_models: bool = False) -> dict:
    if retrain_models or not (ARTIFACTS_DIR / "risk_metrics.json").exists():
        train_diabetes()
        train_cvd()
        train_hypertension()
    if retrain_models or not (ARTIFACTS_DIR / "hospital.joblib").exists():
        hosp_metrics = train_hospital_duration_model()
    else:
        hosp_metrics = json.loads((ARTIFACTS_DIR / "hospital_metrics.json").read_text(encoding="utf-8"))

    risk_metrics = json.loads((ARTIFACTS_DIR / "risk_metrics.json").read_text(encoding="utf-8"))
    ablation = evaluate_static_vs_longitudinal_and_abstention()
    forecast_metrics = train_forecast_models()
    causal_val = run_synthetic_causal_validation()
    rag_eval = evaluate_synthetic_rag()

    fifo_sim = run_queue_simulation(arrivals=15, doctors=3, service=10, emergency_share=0.15, prioritized=False)
    prio_sim = run_queue_simulation(arrivals=15, doctors=3, service=10, emergency_share=0.15, prioritized=True)

    summary = {
        "E1_E3_healthtwin_risk_calibration": risk_metrics,
        "E2_E4_static_vs_longitudinal_and_abstention": ablation,
        "E4_vital_forecasting_vs_persistence": forecast_metrics,
        "E5_causal_ate_recovery_dowhy": causal_val,
        "E6_passport_rag_evaluation": rag_eval,
        "E7_hospital_queue_priority_vs_fifo": {
            "scenario": "arrivals=15/hr, doctors=3, service=10min, emergency_share=15%",
            "duration_regression": hosp_metrics,
            "fifo": fifo_sim,
            "priority_triage": prio_sim,
            "emergency_wait_reduction_min": round(
                (fifo_sim["emergency_mean_wait_minutes"] or 0.0) - (prio_sim["emergency_mean_wait_minutes"] or 0.0), 2
            ),
        },
    }
    (ARTIFACTS_DIR / "research_experiments.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Also mirror summary into research/results/ for paper/report traceability
    res_dir = ROOT / "research" / "results"
    res_dir.mkdir(parents=True, exist_ok=True)
    (res_dir / "research_experiments.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run_all(retrain_models=False), indent=2))
