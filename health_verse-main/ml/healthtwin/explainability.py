"""SHAP and linear feature attribution utilities for HealthTwin predictions."""

from __future__ import annotations

import numpy as np
import pandas as pd
import shap


def explain_prediction(bundle: dict, X_row: pd.DataFrame, top_k: int = 5) -> list[dict]:
    """Return top-k feature contributions using SHAP TreeExplainer or standardized linear weights."""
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
            sv = shap.TreeExplainer(estimator).shap_values(X_imp)
            vals = np.asarray(sv[1] if isinstance(sv, list) else sv)[0]
        elif model_name == "forest":
            sv = shap.TreeExplainer(estimator).shap_values(X_imp)
            arr = np.asarray(sv)
            if arr.ndim == 3:
                vals = arr[0, :, 1]
            elif isinstance(sv, list) and len(sv) > 1:
                vals = np.asarray(sv[1])[0]
            else:
                vals = arr[0]
        else:
            X_sc = pipe.steps[1][1].transform(X_imp)
            vals = X_sc[0] * estimator.coef_[0]

        pairs = [
            {
                "feature": feat,
                "value": None if pd.isna(X_row[feat].iloc[0]) else round(float(X_row[feat].iloc[0]), 3),
                "contribution": round(float(val), 4),
            }
            for feat, val in zip(features, vals)
        ]
        pairs.sort(key=lambda d: abs(d["contribution"]), reverse=True)
        return pairs[:top_k]
    except Exception:
        return []
