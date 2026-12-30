"""Train patient-grouped arrival-to-exit stage duration model."""

from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import GroupShuffleSplit

from ml.common.paths import ARTIFACTS_DIR
from ml.hospital.prepare_data import load_stage_durations


def train_hospital_duration_model() -> dict:
    df, variable_stages, zero_stages = load_stage_durations()
    X = pd.get_dummies(df[["stage", "type", "queue"]], columns=["stage"])
    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42).split(X, groups=df["patient"]))
    model = RandomForestRegressor(n_estimators=150, random_state=42, n_jobs=2).fit(X.iloc[tr], df["duration"].iloc[tr])
    preds = model.predict(X.iloc[te])
    median_pred = np.repeat(df["duration"].iloc[tr].median(), len(te))

    metrics = {
        "target": "arrival-to-exit duration, not pure waiting time",
        "records": int(len(df)),
        "mae": round(float(mean_absolute_error(df["duration"].iloc[te], preds)), 4),
        "median_baseline_mae": round(float(mean_absolute_error(df["duration"].iloc[te], median_pred)), 4),
        "variable_queue_stages": variable_stages,
        "zero_queue_stages": zero_stages,
        "excluded_files": ["OutPatientDepartment (arrival timestamp absent)"],
    }
    joblib.dump((model, list(X.columns)), ARTIFACTS_DIR / "hospital.joblib")
    (ARTIFACTS_DIR / "hospital_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


if __name__ == "__main__":
    print(json.dumps(train_hospital_duration_model(), indent=2))
