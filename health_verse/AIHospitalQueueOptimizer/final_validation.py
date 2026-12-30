import pandas as pd
import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "Data_Raw"
OUTPUT_DIR = BASE_DIR / "Outputs"

OUTPUT_DIR.mkdir(exist_ok=True)

files = [
    "CheckBloodPressure.csv",
    "CheckPatientType.csv",
    "Fill_Information.csv",
    "MedicalRecord1.csv",
    "MedicalRecord2.csv",
    "MedicalRecord3.csv",
    "MedicalRecord4.csv",
    "OutPatientDepartment.csv",
    "Triage.csv"
]


def parse_waiting_value(raw_value, actual_minutes):
    """Find the decimal scale that best matches the timestamp duration."""
    if pd.isna(raw_value) or pd.isna(actual_minutes):
        return None, None

    text_value = str(raw_value).strip()
    digits = re.sub(r"[^0-9]", "", text_value)

    if not digits:
        return None, None

    number = int(digits)

    candidates = [
        number / (10 ** decimal_places)
        for decimal_places in range(len(digits) + 1)
    ]

    best_value = min(
        candidates,
        key=lambda value: abs(value - actual_minutes)
    )

    difference = abs(best_value - actual_minutes)
    return best_value, difference


summary = []
waiting_audit = []

for filename in files:
    file_path = RAW_DIR / filename

    if not file_path.exists():
        file_path = BASE_DIR / filename

    if not file_path.exists():
        print(f"File not found: {filename}")
        continue

    df = pd.read_csv(file_path, sep=",", dtype=str)
    df.columns = df.columns.str.strip()

    missing = int(df.isna().sum().sum())
    duplicates = int(df.duplicated().sum())

    result = {
        "file": filename,
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "missing_values": missing,
        "duplicate_rows": duplicates,
        "waiting_time_checked": False,
        "waiting_time_matches": None,
        "waiting_time_mismatches": None
    }

    # Find arrival, exit and waiting-time columns
    arrival_cols = [
        c for c in df.columns
        if "arrival time" in c.lower()
    ]

    exit_cols = [
        c for c in df.columns
        if "exiting time" in c.lower()
    ]

    waiting_cols = [
        c for c in df.columns
        if "waiting time" in c.lower()
    ]

    if arrival_cols and exit_cols and waiting_cols:
        arrival_col = arrival_cols[0]
        exit_col = exit_cols[0]
        waiting_col = waiting_cols[0]

        arrival = pd.to_datetime(
            df[arrival_col].str.strip(),
            errors="coerce",
            dayfirst=True
        )

        exit_time = pd.to_datetime(
            df[exit_col].str.strip(),
            errors="coerce",
            dayfirst=True
        )

        actual_minutes = (
            exit_time - arrival
        ).dt.total_seconds() / 60

        matches = 0
        mismatches = 0

        for index in df.index:
            actual = actual_minutes.loc[index]
            raw = df.loc[index, waiting_col]

            inferred, difference = parse_waiting_value(raw, actual)

            if inferred is None or pd.isna(actual) or actual < 0:
                status = "REVIEW"
                mismatches += 1
            elif difference <= 0.02:
                status = "MATCH"
                matches += 1
            else:
                status = "REVIEW"
                mismatches += 1

            waiting_audit.append({
                "file": filename,
                "row_number": int(index) + 2,
                "original_waiting_time": raw,
                "timestamp_difference_minutes": (
                    round(float(actual), 6)
                    if pd.notna(actual) else None
                ),
                "inferred_waiting_time_minutes": (
                    round(float(inferred), 6)
                    if inferred is not None else None
                ),
                "difference_minutes": (
                    round(float(difference), 6)
                    if difference is not None else None
                ),
                "status": status
            })

        result["waiting_time_checked"] = True
        result["waiting_time_matches"] = matches
        result["waiting_time_mismatches"] = mismatches

    # Keep utilization and LOS values unchanged.
    # They need separate source-based validation.
    result["utilization_columns"] = [
        c for c in df.columns if "utilization" in c.lower()
    ]
    result["los_columns"] = [
        c for c in df.columns
        if "length of stay" in c.lower()
        or "los without queues" in c.lower()
    ]

    summary.append(result)

    print(f"\n{filename}")
    print(f"Rows: {len(df)}")
    print(f"Missing values: {missing}")
    print(f"Duplicate rows: {duplicates}")

    if result["waiting_time_checked"]:
        print("Waiting Time matches:", result["waiting_time_matches"])
        print("Waiting Time needs review:", result["waiting_time_mismatches"])
    else:
        print("Waiting Time timestamp comparison: Not available")


# Save reports
with open(OUTPUT_DIR / "final_validation_summary.json", "w") as f:
    json.dump(summary, f, indent=4)

pd.DataFrame(waiting_audit).to_csv(
    OUTPUT_DIR / "waiting_time_audit.csv",
    index=False
)

print("\n--------------------------------")
print("FINAL VALIDATION COMPLETED")
print("Reports saved in Outputs folder")
print("--------------------------------")