"""Clinical coding constants and feature schemas for HealthTwin."""

from __future__ import annotations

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
