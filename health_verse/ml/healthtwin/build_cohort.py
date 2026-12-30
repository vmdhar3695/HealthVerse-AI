"""Build time-aware 5-year sliding-landmark longitudinal cohorts from cleaned Synthea EHR CSVs."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.common.paths import SYNTHEA_DIR
from ml.healthtwin.feature_engineering import OBS_CODES, PRIOR_COND_CODES, SMOKING_CODE, SMOKING_MAP, TARGETS

DAY_NS = 86400 * 10**9
YR_NS = int(365.25 * DAY_NS)
H_NS = 5 * 365 * DAY_NS
STEP_NS = 730 * DAY_NS
LOOKBACK_NS = 5 * 365 * DAY_NS


def _to_ns(series: pd.Series) -> np.ndarray:
    return pd.to_datetime(series, utc=True, errors="coerce").dt.as_unit("ns").astype("int64").to_numpy()


def build_longitudinal_cohort() -> pd.DataFrame:
    """Construct adult sliding-landmark rows with strict pre-index history (no future leakage)."""
    p = pd.read_csv(SYNTHEA_DIR / "patients.csv")
    e = pd.read_csv(SYNTHEA_DIR / "encounters.csv")
    o = pd.read_csv(SYNTHEA_DIR / "observations.csv", dtype={"CODE": str})
    c = pd.read_csv(SYNTHEA_DIR / "conditions.csv", dtype={"CODE": str})
    m = pd.read_csv(SYNTHEA_DIR / "medications.csv", dtype={"CODE": str})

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
