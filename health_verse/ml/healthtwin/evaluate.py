"""Unified E1-E7 research evaluation entrypoint across HealthTwin, Causal Sim, RAG, and Hospital."""

from __future__ import annotations

import json

from ml.common.paths import ARTIFACTS_DIR
from ml.healthtwin.causal_simulation import run_synthetic_causal_validation
from ml.healthtwin.forecasting import train_forecast_models
from ml.healthtwin.train_cardiovascular import main as train_cvd
from ml.healthtwin.train_diabetes import main as train_diabetes
from ml.healthtwin.train_hypertension import main as train_hypertension
from ml.hospital.queue_simulation import run_queue_simulation
from ml.hospital.train_wait_time import train_hospital_duration_model
from ml.rag.evaluate_rag import evaluate_synthetic_rag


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
    forecast_metrics = train_forecast_models()
    causal_val = run_synthetic_causal_validation()
    rag_eval = evaluate_synthetic_rag()

    fifo_sim = run_queue_simulation(arrivals=15, doctors=3, service=10, emergency_share=0.15, prioritized=False)
    prio_sim = run_queue_simulation(arrivals=15, doctors=3, service=10, emergency_share=0.15, prioritized=True)

    summary = {
        "E1_E3_healthtwin_risk_calibration": risk_metrics,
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
    return summary


if __name__ == "__main__":
    print(json.dumps(run_all(retrain_models=False), indent=2))
