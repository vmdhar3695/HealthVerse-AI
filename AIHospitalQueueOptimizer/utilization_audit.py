import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "Data_Raw"
OUTPUT_DIR = BASE_DIR / "Outputs"

files = [
    "MedicalRecord1.csv",
    "MedicalRecord2.csv",
    "MedicalRecord3.csv",
    "MedicalRecord4.csv",
    "Triage.csv"
]

results = []

for filename in files:
    path = RAW_DIR / filename

    if not path.exists():
        path = BASE_DIR / filename

    df = pd.read_csv(path, dtype=str)
    df.columns = df.columns.str.strip()

    column = next(
        (c for c in df.columns if "utilization" in c.lower()),
        None
    )

    if column is None:
        continue

    for index, value in df[column].items():
        results.append({
            "Dataset": filename,
            "Row": index + 2,
            "Original_Utilization": value
        })

audit = pd.DataFrame(results)

OUTPUT_DIR.mkdir(exist_ok=True)
audit.to_csv(
    OUTPUT_DIR / "utilization_audit.csv",
    index=False
)

print("Utilization audit completed.")
print("Total records:", len(audit))
print(audit.groupby("Dataset").size())
print("Report saved in Outputs/utilization_audit.csv")