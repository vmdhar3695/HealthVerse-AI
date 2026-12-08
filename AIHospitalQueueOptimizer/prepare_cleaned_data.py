
from pathlib import Path
import pandas as pd
import json

# Project folders
BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "Data_Raw"
CLEAN_DIR = BASE_DIR / "Data_Cleaned"
OUTPUT_DIR = BASE_DIR / "Outputs"

CLEAN_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# Dataset files
csv_files = [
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

report = {}

for filename in csv_files:
    file_path = RAW_DIR / filename

    if not file_path.exists():
        print(f"Missing file: {filename}")
        continue

    # Read original CSV without modifying numeric encodings
    df = pd.read_csv(file_path, dtype=str)

    original_rows = len(df)

    # Standardize column names only
    df.columns = df.columns.str.strip()

    # Identify quality issues
    missing_values = int(df.isnull().sum().sum())
    duplicate_rows = int(df.duplicated().sum())

    # Preserve all rows and values
    output_path = CLEAN_DIR / filename
    df.to_csv(output_path, index=False)

    report[filename] = {
        "original_rows": original_rows,
        "saved_rows": len(df),
        "columns": len(df.columns),
        "missing_values": missing_values,
        "duplicate_rows": duplicate_rows,
        "column_names_trimmed": True,
        "numeric_values_modified": False
    }

    print(f"Saved: {filename} | Rows: {len(df)}")

# Save preparation report
report_path = OUTPUT_DIR / "cleaning_preparation_report.json"

with open(report_path, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=4)

print("\nData preparation completed.")
print(f"Cleaned files: {CLEAN_DIR}")
print(f"Report saved: {report_path}")
