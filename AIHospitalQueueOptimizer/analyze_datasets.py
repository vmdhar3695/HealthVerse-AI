
from pathlib import Path
import pandas as pd
import json

# Project folders
BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "Data_Raw"
OUTPUT_DIR = BASE_DIR / "Outputs"

OUTPUT_DIR.mkdir(exist_ok=True)

# CSV files to inspect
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

    print(f"\nInspecting: {filename}")

    try:
        # Semicolon is the delimiter in these source files
        df = pd.read_csv(file_path, sep=",", dtype=str)
        df.columns = df.columns.str.strip()

        report[filename] = {
            "rows": int(len(df)),
            "columns_count": int(len(df.columns)),
            "columns": list(df.columns),
            "missing_values": {
                str(k): int(v)
                for k, v in df.isnull().sum().items()
            },
            "duplicate_rows": int(df.duplicated().sum()),
            "file_size_bytes": int(file_path.stat().st_size)
        }

        print("Rows:", len(df))
        print("Columns:", len(df.columns))
        print("Missing values:", df.isnull().sum().sum())
        print("Duplicate rows:", df.duplicated().sum())
        print("Column names:", list(df.columns))

    except Exception as error:
        report[filename] = {"error": str(error)}
        print("Error:", error)

# Save quality report
report_path = OUTPUT_DIR / "initial_data_quality_report.json"

with open(report_path, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=4, ensure_ascii=False)

print("\n--------------------------------")
print("INITIAL DATA INSPECTION COMPLETE")
print("Report saved at:", report_path)
print("--------------------------------")


import csv

for filename in csv_files:
    path = RAW_DIR / filename

    print(f"\n--- {filename} ---")

    with open(path, "r", encoding="utf-8-sig") as f:
        for i in range(2):
            line = f.readline()
            print(f"Line {i + 1}:", repr(line))

    with open(path, "r", encoding="utf-8-sig") as f:
        sample = f.read(500)

    try:
        dialect = csv.Sniffer().sniff(
            sample,
            delimiters=",;\t|"
        )
        print("Detected delimiter:", repr(dialect.delimiter))
    except csv.Error:
        print("Delimiter could not be detected automatically.")
