"""Calibrated training and patient-grouped cross-validation for HealthTwin targets."""

from __future__ import annotations

import json
import warnings

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from ml.common.metrics import compute_ece
from ml.common.paths import ARTIFACTS_DIR
from ml.healthtwin.build_cohort import build_longitudinal_cohort
from ml.healthtwin.feature_engineering import FEATURES

warnings.filterwarnings("ignore")


def model_candidates() -> dict[str, object]:
    return {
        "logistic": make_pipeline(
            SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(),
            LogisticRegression(max_iter=500, C=1.0),
        ),
        "forest": make_pipeline(
            SimpleImputer(strategy="median", keep_empty_features=True),
            RandomForestClassifier(
                n_estimators=120,
                max_depth=8,
                min_samples_leaf=10,
                random_state=42,
                n_jobs=2,
            ),
        ),
        "xgboost": make_pipeline(
            SimpleImputer(strategy="median", keep_empty_features=True),
            XGBClassifier(
                n_estimators=120,
                max_depth=3,
                learning_rate=0.05,
                subsample=0.8,
                colsample_bytree=0.8,
                random_state=42,
                n_jobs=2,
                eval_metric="logloss",
            ),
        ),
    }


def train_and_calibrate_targets(targets: list[str], cohort_df: pd.DataFrame | None = None) -> dict:
    """Evaluate LR/RF/XGBoost via StratifiedGroupKFold, calibrate probabilities, and save bundles."""
    d = cohort_df if cohort_df is not None else build_longitudinal_cohort()
    metrics_path = ARTIFACTS_DIR / "risk_metrics.json"
    report = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    sgkf = StratifiedGroupKFold(n_splits=5)

    for target in targets:
        sub = d.dropna(subset=[target]).copy()
        y = sub[target].astype(int).to_numpy()
        X = sub[FEATURES].astype(float)
        groups = sub["patient"].to_numpy()
        pos_patients = int(sub.loc[sub[target] == 1, "patient"].nunique())

        entry: dict[str, object] = {
            "landmarks": int(len(sub)),
            "positive_landmarks": int(y.sum()),
            "unique_patients": int(sub["patient"].nunique()),
            "positive_patients": pos_patients,
            "horizon_days": 1825,
        }

        if len(np.unique(y)) < 2 or pos_patients < 15:
            entry["status"] = "insufficient_outcomes"
            report[target] = entry
            continue

        best_name, best_auroc = None, -1.0
        candidates = model_candidates()

        for mname, base_model in candidates.items():
            oof_raw = np.zeros(len(sub))
            oof_cal = np.zeros(len(sub))
            for tr_idx, te_idx in sgkf.split(X, y, groups):
                X_tr, y_tr, g_tr = X.iloc[tr_idx], y[tr_idx], groups[tr_idx]
                X_te = X.iloc[te_idx]

                m_raw = clone(base_model)
                m_raw.fit(X_tr, y_tr)
                oof_raw[te_idx] = m_raw.predict_proba(X_te)[:, 1]

                inner_cv = StratifiedGroupKFold(n_splits=2)
                cal = CalibratedClassifierCV(
                    clone(base_model),
                    method="sigmoid",
                    cv=list(inner_cv.split(X_tr, y_tr, g_tr)),
                )
                cal.fit(X_tr, y_tr)
                oof_cal[te_idx] = cal.predict_proba(X_te)[:, 1]

            auroc = float(roc_auc_score(y, oof_cal))
            auprc = float(average_precision_score(y, oof_cal))
            brier_raw = float(brier_score_loss(y, oof_raw))
            brier_cal = float(brier_score_loss(y, oof_cal))
            ece_raw = compute_ece(y, oof_raw)
            ece_cal = compute_ece(y, oof_cal)

            entry[mname] = {
                "auroc": round(auroc, 4),
                "auprc": round(auprc, 4),
                "brier_raw": round(brier_raw, 4),
                "brier_cal": round(brier_cal, 4),
                "ece_raw": round(ece_raw, 4),
                "ece_cal": round(ece_cal, 4),
            }
            if auroc > best_auroc:
                best_auroc = auroc
                best_name = mname

        best_pipe = clone(candidates[best_name])
        final_cal = CalibratedClassifierCV(
            best_pipe,
            method="sigmoid",
            cv=list(StratifiedGroupKFold(n_splits=3).split(X, y, groups)),
        )
        final_cal.fit(X, y)

        expl_pipe = clone(candidates[best_name])
        expl_pipe.fit(X, y)

        bounds = {
            col: {
                "p01": float(np.nanpercentile(X[col], 1)) if X[col].notna().any() else None,
                "p99": float(np.nanpercentile(X[col], 99)) if X[col].notna().any() else None,
                "median": float(np.nanmedian(X[col])) if X[col].notna().any() else 0.0,
            }
            for col in FEATURES
        }

        bundle = {
            "target": target,
            "model_name": best_name,
            "features": FEATURES,
            "calibrated_model": final_cal,
            "explainer_pipeline": expl_pipe,
            "metrics": entry[best_name],
            "bounds": bounds,
            "prevalence": float(y.mean()),
        }
        joblib.dump(bundle, ARTIFACTS_DIR / f"{target}.joblib")
        entry["best_model"] = best_name
        entry["status"] = "synthetic_longitudinal_5y_research"
        report[target] = entry

    metrics_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
