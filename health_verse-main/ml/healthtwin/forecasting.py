"""Temporal Vital Trend Forecasting (Ridge Lag Regression vs Persistence)."""

from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.common.paths import ARTIFACTS_DIR, SYNTHEA_DIR

FORECAST_VITALS = {
    "8480-6": "sbp",
    "8462-4": "dbp",
    "39156-5": "bmi",
    "8867-4": "hr",
}

FORECAST_FEATURES = ["last_val", "prev_val", "delta_per_year", "hist_mean", "age", "horizon_years"]


def build_vital_transitions(max_per_patient: int = 8) -> dict[str, pd.DataFrame]:
    p = pd.read_csv(SYNTHEA_DIR / "patients.csv")
    o = pd.read_csv(SYNTHEA_DIR / "observations.csv", dtype={"CODE": str})
    bdate_map = dict(zip(p["Id"], pd.to_datetime(p["BIRTHDATE"], utc=True, errors="coerce")))
    o["DATE_dt"] = pd.to_datetime(o["DATE"], utc=True, errors="coerce")
    o["val_num"] = pd.to_numeric(o["VALUE"], errors="coerce")

    datasets: dict[str, list[dict]] = {v: [] for v in FORECAST_VITALS.values()}
    sub = o[o["CODE"].isin(FORECAST_VITALS.keys()) & o["val_num"].notna()].sort_values("DATE_dt")

    for (pid, code), grp in sub.groupby(["PATIENT", "CODE"]):
        bdate = bdate_map.get(pid)
        if bdate is None or len(grp) < 4:
            continue
        name = FORECAST_VITALS[code]
        dates = grp["DATE_dt"].to_numpy()
        vals = grp["val_num"].to_numpy(dtype=float)

        indices = list(range(2, len(vals) - 1))
        if len(indices) > max_per_patient:
            step = max(1, len(indices) // max_per_patient)
            indices = indices[::step][:max_per_patient]

        for idx in indices:
            age = (pd.Timestamp(dates[idx]) - bdate).days / 365.25
            if age < 18:
                continue
            horizon_years = (pd.Timestamp(dates[idx + 1]) - pd.Timestamp(dates[idx])).days / 365.25
            if not (0.05 <= horizon_years <= 5.0):
                continue
            dt_prev = max((pd.Timestamp(dates[idx]) - pd.Timestamp(dates[idx - 1])).days / 365.25, 0.05)
            datasets[name].append(
                {
                    "patient": pid,
                    "last_val": float(vals[idx]),
                    "prev_val": float(vals[idx - 1]),
                    "delta_per_year": float(np.clip((vals[idx] - vals[idx - 1]) / dt_prev, -50.0, 50.0)),
                    "hist_mean": float(np.mean(vals[: idx + 1])),
                    "age": float(age),
                    "horizon_years": float(horizon_years),
                    "target": float(vals[idx + 1]),
                }
            )

    return {k: pd.DataFrame(v) for k, v in datasets.items()}


def train_forecast_models() -> dict:
    datasets = build_vital_transitions()
    bundles: dict[str, dict] = {}
    metrics: dict[str, dict] = {}

    for vital, df in datasets.items():
        if len(df) < 50:
            metrics[vital] = {"status": "insufficient_transitions", "rows": int(len(df))}
            continue
        X = df[FORECAST_FEATURES]
        y = df["target"].to_numpy()
        groups = df["patient"].to_numpy()
        tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42).split(X, y, groups))

        model = make_pipeline(StandardScaler(), Ridge(alpha=10.0))
        model.fit(X.iloc[tr], y[tr])
        preds = model.predict(X.iloc[te])
        persist = X.iloc[te]["last_val"].to_numpy()

        mae_ridge = float(mean_absolute_error(y[te], preds))
        mae_persist = float(mean_absolute_error(y[te], persist))
        rmse_ridge = float(root_mean_squared_error(y[te], preds))
        rmse_persist = float(root_mean_squared_error(y[te], persist))

        final_model = make_pipeline(StandardScaler(), Ridge(alpha=10.0)).fit(X, y)
        bundles[vital] = {
            "model": final_model,
            "features": FORECAST_FEATURES,
            "test_mae": round(mae_ridge, 3),
            "test_rmse": round(rmse_ridge, 3),
        }
        metrics[vital] = {
            "transitions": int(len(df)),
            "unique_patients": int(df["patient"].nunique()),
            "ridge_mae": round(mae_ridge, 4),
            "persistence_mae": round(mae_persist, 4),
            "ridge_rmse": round(rmse_ridge, 4),
            "persistence_rmse": round(rmse_persist, 4),
            "beats_persistence_mae": bool(mae_ridge <= mae_persist),
        }

    joblib.dump(bundles, ARTIFACTS_DIR / "forecast_models.joblib")
    (ARTIFACTS_DIR / "forecast_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("Saved forecast_metrics.json")
    return metrics


if __name__ == "__main__":
    train_forecast_models()
