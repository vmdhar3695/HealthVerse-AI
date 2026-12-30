"""Audit and document adult-onset Hypertension abstention on the 1,171-patient Synthea sample."""

from __future__ import annotations

import json
import pandas as pd

from ml.common.paths import ARTIFACTS_DIR, SYNTHEA_DIR


def main() -> dict:
    p = pd.read_csv(SYNTHEA_DIR / "patients.csv")
    c = pd.read_csv(SYNTHEA_DIR / "conditions.csv", dtype={"CODE": str})
    p["BIRTHDATE_dt"] = pd.to_datetime(p["BIRTHDATE"], utc=True, errors="coerce")
    c["START_dt"] = pd.to_datetime(c["START"], utc=True, errors="coerce")

    htn = c[c["CODE"] == "59621000"].groupby("PATIENT")["START_dt"].min().reset_index().merge(
        p[["Id", "BIRTHDATE_dt"]], left_on="PATIENT", right_on="Id"
    )
    htn["age"] = (htn["START_dt"] - htn["BIRTHDATE_dt"]).dt.days / 365.25
    adult_ge_19 = int((htn["age"] >= 19).sum())

    metrics_path = ARTIFACTS_DIR / "risk_metrics.json"
    report = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    report["hypertension"] = {
        "status": "abstained_synthetic_artifact",
        "total_diagnoses": int(len(htn)),
        "adult_diagnoses_ge_19": adult_ge_19,
        "reason": "282 of 302 Synthea Hypertension diagnoses occur at age 18.09-18.15 (only 20 adult diagnoses >= 19), preventing reliable adult-onset longitudinal risk training on this sample alone.",
    }
    metrics_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["hypertension"], indent=2))
    return report["hypertension"]


if __name__ == "__main__":
    main()
