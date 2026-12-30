"""Prepare cleaned Zenodo emergency healthcare stage records for duration modeling."""

from __future__ import annotations

import pandas as pd

from ml.common.paths import HOSPITAL_DIR


def load_stage_durations() -> tuple[pd.DataFrame, list[str], list[str]]:
    rows = []
    zero_queue_stages: list[str] = []
    variable_queue_stages: list[str] = []

    for f in sorted(HOSPITAL_DIR.glob("*.csv")):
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

    return pd.DataFrame(rows), variable_queue_stages, zero_queue_stages
