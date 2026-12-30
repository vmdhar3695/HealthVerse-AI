"""HealthVerse AI — Phase 1/2 Bridge ML Training Pipeline.

Builds time-aware 5-year sliding-landmark cohorts from cleaned Synthea EHR tables
using strict patient-grouped cross-validation (StratifiedGroupKFold), evaluates
calibrated classifiers (Logistic Regression, Random Forest, XGBoost), saves
explanation-ready bundles (SHAP / linear coefficients + OOD bounds), and trains
the hospital stage-duration baseline model.
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    mean_absolute_error,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "source_data" / "HealthTwin" / "Cleaned_Data"
HOSP_DATA = ROOT / "source_data" / "AIHospitalQueueOptimizer" / "Data_Cleaned"
OUT = ROOT / "artifacts"
OUT.mkdir(exist_ok=True)

OBS_CODES = {
    "8480-6": "sbp",
    "8462-4": "dbp",
    "8867-4": "hr",
    "39156-5": "bmi",
    "29463-7": "weight",
    "2093-3": "chol_total",
    "2085-9": "hdl",
    "18262-6": "ldl",
    "2571-8": "trig",
    "2339-0": "glucose",
    "4548-4": "hba1c",
    "38483-4": "creatinine",
}
CODES = OBS_CODES

PRIOR_COND_CODES = {
    "15777000": "prior_prediabetes",
    "59621000": "prior_hypertension",
    "162864005": "prior_obesity",
    "55822004": "prior_hyperlipidemia",
    "237602007": "prior_metabolic_syn",
}

SMOKING_CODE = "72166-2"
SMOKING_MAP = {
    "Never smoker": 0.0,
    "Former smoker": 1.0,
    "Current every day smoker": 2.0,
}

TARGETS = {
    "diabetes": ["44054006"],
    "prediabetes": ["15777000"],
    "hyperlipidemia": ["55822004"],
    "cvd_composite": ["53741008", "414545008", "22298006", "230690007"],
}

FEATURES = [
    "age",
    "female",
    "smoking",
    "encounters_total",
    "encounters_5y",
    "medications_total",
    "n_missing_core",
    *OBS_CODES.values(),
    "sbp_mean5y",
    "sbp_slope5y",
    "bmi_mean5y",
    "bmi_slope5y",
    "weight_slope5y",
    *PRIOR_COND_CODES.values(),
]

DAY_NS = 86400 * 10**9
YR_NS = int(365.25 * DAY_NS)
H_NS = 5 * 365 * DAY_NS
STEP_NS = 730 * DAY_NS
LOOKBACK_NS = 5 * 365 * DAY_NS


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    """Compute 10-bin Expected Calibration Error."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        if mask.sum() > 0:
            ece += (mask.sum() / len(y_true)) * abs(float(y_true[mask].mean()) - float(y_prob[mask].mean()))
    return float(ece)


def _to_ns(series: pd.Series) -> np.ndarray:
    return pd.to_datetime(series, utc=True, errors="coerce").dt.as_unit("ns").astype("int64").to_numpy()


def cohort() -> pd.DataFrame:
    """Build 5-year sliding-landmark longitudinal cohort without future leakage."""
    p = pd.read_csv(DATA / "patients.csv")
    e = pd.read_csv(DATA / "encounters.csv")
    o = pd.read_csv(DATA / "observations.csv", dtype={"CODE": str})
    c = pd.read_csv(DATA / "conditions.csv", dtype={"CODE": str})
    m = pd.read_csv(DATA / "medications.csv", dtype={"CODE": str})

    p["BIRTHDATE_ns"] = _to_ns(p["BIRTHDATE"])
    e["START_ns"] = _to_ns(e["START"])
    o["DATE_ns"] = _to_ns(o["DATE"])
    c["START_ns"] = _to_ns(c["START"])
    m["START_ns"] = _to_ns(m["START"])
    o["val_num"] = pd.to_numeric(o["VALUE"], errors="coerce")

    enc_arr = {pid: np.sort(grp["START_ns"].to_numpy()) for pid, grp in e.groupby("PATIENT")}
    med_arr = {pid: np.sort(grp["START_ns"].to_numpy()) for pid, grp in m.groupby("PATIENT")}

    obs_num = o[o["CODE"].isin(OBS_CODES.keys()) & o["val_num"].notna()].sort_values("DATE_ns")
    obs_arr = {
        (pid, code): (grp["DATE_ns"].to_numpy(), grp["val_num"].to_numpy(dtype=float))
        for (pid, code), grp in obs_num.groupby(["PATIENT", "CODE"])
    }

    smk_df = o[o["CODE"] == SMOKING_CODE].sort_values("DATE_ns")
    smk_arr = {
        pid: (grp["DATE_ns"].to_numpy(), np.array([SMOKING_MAP.get(v, np.nan) for v in grp["VALUE"]], dtype=float))
        for pid, grp in smk_df.groupby("PATIENT")
    }

    cond_first = c.groupby(["PATIENT", "CODE"])["START_ns"].min().to_dict()

    rows = []
    for _, pr in p.iterrows():
        pid = pr["Id"]
        ev = enc_arr.get(pid)
        if ev is None or len(ev) == 0:
            continue
        min_enc, max_enc = int(ev[0]), int(ev[-1])
        bdate = int(pr["BIRTHDATE_ns"])
        t = max(min_enc + 2 * 365 * DAY_NS, bdate + int(18.5 * YR_NS))
        md = med_arr.get(pid, np.empty(0, dtype=np.int64))
        smk = smk_arr.get(pid)

        dx_dates = {}
        for tname, tcodes in TARGETS.items():
            vals = [cond_first.get((pid, code)) for code in tcodes if (pid, code) in cond_first]
            dx_dates[tname] = min(vals) if vals else None
        prior_dates = {pname: cond_first.get((pid, pcode)) for pcode, pname in PRIOR_COND_CODES.items()}

        while t + H_NS <= max_enc:
            i_enc = int(np.searchsorted(ev, t, side="right"))
            i_enc5 = int(np.searchsorted(ev, t - LOOKBACK_NS, side="left"))
            i_med = int(np.searchsorted(md, t, side="right"))

            row: dict[str, object] = {
                "patient": pid,
                "age": (t - bdate) / YR_NS,
                "female": 1.0 if pr["GENDER"] == "F" else 0.0,
                "encounters_total": float(i_enc),
                "encounters_5y": float(i_enc - i_enc5),
                "medications_total": float(i_med),
            }
            if smk is not None:
                idx_s = int(np.searchsorted(smk[0], t, side="right")) - 1
                row["smoking"] = float(smk[1][idx_s]) if idx_s >= 0 else np.nan
            else:
                row["smoking"] = np.nan

            n_missing_core = 0
            for code, name in OBS_CODES.items():
                pair = obs_arr.get((pid, code))
                hi = int(np.searchsorted(pair[0], t, side="right")) if pair is not None else 0
                if hi > 0:
                    ts, vs = pair
                    latest_val = float(vs[hi - 1])
                    row[name] = latest_val
                    if name in {"sbp", "bmi", "weight"}:
                        lo = int(np.searchsorted(ts, t - LOOKBACK_NS, side="left"))
                        if hi > lo:
                            sub_v, sub_t = vs[lo:hi], ts[lo:hi]
                            span_yr = (int(sub_t[-1]) - int(sub_t[0])) / YR_NS
                            slope = float((sub_v[-1] - sub_v[0]) / span_yr) if span_yr >= 0.1 else 0.0
                            mean5 = float(np.mean(sub_v))
                        else:
                            slope, mean5 = 0.0, latest_val
                        if name in {"sbp", "bmi"}:
                            row[f"{name}_mean5y"] = mean5
                        row[f"{name}_slope5y"] = slope
                else:
                    row[name] = np.nan
                    if name in {"sbp", "bmi"}:
                        row[f"{name}_mean5y"] = np.nan
                        row[f"{name}_slope5y"] = np.nan
                    elif name == "weight":
                        row["weight_slope5y"] = np.nan
                    if name in {"sbp", "dbp", "bmi", "hr"}:
                        n_missing_core += 1

            row["n_missing_core"] = float(n_missing_core)
            for pname, dxd in prior_dates.items():
                row[pname] = 1.0 if (dxd is not None and dxd <= t) else 0.0

            for tname, dxd in dx_dates.items():
                if dxd is not None and dxd <= t:
                    row[tname] = np.nan
                elif dxd is not None and dxd <= t + H_NS:
                    row[tname] = 1.0
                else:
                    row[tname] = 0.0

            rows.append(row)
            t += STEP_NS

    return pd.DataFrame(rows)


def _model_candidates() -> dict[str, object]:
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


def train() -> dict:
    """Train and evaluate patient-grouped longitudinal HealthTwin models."""
    d = cohort()
    report: dict[str, dict] = {}
    sgkf = StratifiedGroupKFold(n_splits=5)

    for target in TARGETS:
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
        candidates = _model_candidates()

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

        # Fit best calibrated model + explanation pipeline on full target cohort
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
        joblib.dump(bundle, OUT / f"{target}.joblib")

        entry["best_model"] = best_name
        entry["status"] = "synthetic_longitudinal_5y_research"
        report[target] = entry

    # Document Hypertension audit explicitly
    report["hypertension"] = {
        "status": "abstained_synthetic_artifact",
        "reason": "282 of 302 Synthea Hypertension diagnoses occur at age 18.09-18.15 (only 20 adult diagnoses >= 19), preventing reliable adult-onset longitudinal risk training on this sample alone.",
    }

    (OUT / "risk_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Saved risk_metrics.json:", json.dumps(report, indent=2))
    return report


def hospital() -> dict:
    """Train arrival-to-exit stage duration model with patient-grouped split."""
    rows = []
    zero_queue_stages = []
    variable_queue_stages = []

    for f in sorted(HOSP_DATA.glob("*.csv")):
        d = pd.read_csv(f)
        arrival = next((c for c in d if "Arrival Time" in c), None)
        exit_col = next((c for c in d if "Exiting Time" in c), None)
        if not arrival or not exit_col:
            continue
        a = pd.to_datetime(d[arrival].astype(str).str.strip(), errors="coerce", dayfirst=True)
        b = pd.to_datetime(d[exit_col].astype(str).str.strip(), errors="coerce", dayfirst=True)
        q_col = pd.to_numeric(d["Queue Count Before Processing"], errors="coerce")
        if q_col.max() == 0:
            zero_queue_stages.append(f.stem)
        else:
            variable_queue_stages.append(f.stem)

        for i, r in d.iterrows():
            duration = (b[i] - a[i]).total_seconds() / 60.0
            if 0 <= duration <= 1440:
                rows.append(
                    {
                        "patient": str(r["Patient ID"]),
                        "stage": f.stem,
                        "type": int(r["Patient Type"]),
                        "queue": float(q_col.iloc[i]),
                        "duration": float(duration),
                    }
                )

    df = pd.DataFrame(rows)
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
        "variable_queue_stages": variable_queue_stages,
        "zero_queue_stages": zero_queue_stages,
        "excluded_files": ["OutPatientDepartment (arrival timestamp absent)"],
    }
    joblib.dump((model, list(X.columns)), OUT / "hospital.joblib")
    (OUT / "hospital_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("Saved hospital_metrics.json:", json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    train()
    hospital()
