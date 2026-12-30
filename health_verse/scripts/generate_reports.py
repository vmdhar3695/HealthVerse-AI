"""Generate synthetic medical report PDFs + ground-truth structured JSON from Synthea records.

Also evaluates PDF extraction accuracy (numeric value match rate) for Health Passport validation.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from fpdf import FPDF
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
SYNTHEA = ROOT / "HealthTwin" / "Cleaned_Data"
OUT_DIR = ROOT / "datasets" / "synthetic_reports"
ART_DIR = ROOT / "ml" / "artifacts"

LAB_CODES = {
    "8480-6": ("Systolic Blood Pressure", "mmHg"),
    "8462-4": ("Diastolic Blood Pressure", "mmHg"),
    "8867-4": ("Heart Rate", "/min"),
    "39156-5": ("Body Mass Index (BMI)", "kg/m2"),
    "2339-0": ("Glucose", "mg/dL"),
    "4548-4": ("Hemoglobin A1c", "%"),
    "2093-3": ("Total Cholesterol", "mg/dL"),
    "2085-9": ("HDL Cholesterol", "mg/dL"),
    "18262-6": ("LDL Cholesterol", "mg/dL"),
    "2571-8": ("Triglycerides", "mg/dL"),
}


def generate_synthetic_reports(limit_patients: int = 12) -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ART_DIR.mkdir(exist_ok=True)

    patients = pd.read_csv(SYNTHEA / "patients.csv")
    obs = pd.read_csv(SYNTHEA / "observations.csv", dtype={"CODE": str})
    conds = pd.read_csv(SYNTHEA / "conditions.csv", dtype={"CODE": str})
    meds = pd.read_csv(SYNTHEA / "medications.csv", dtype={"CODE": str})

    obs["val_num"] = pd.to_numeric(obs["VALUE"], errors="coerce")
    # Pick adult patients with rich lab panels
    lab_counts = obs[obs["CODE"].isin(["2339-0", "4548-4", "2093-3"])].groupby("PATIENT")["CODE"].nunique()
    rich_pids = lab_counts[lab_counts >= 2].index.tolist()[:limit_patients]
    if len(rich_pids) < limit_patients:
        extra = [pid for pid in patients["Id"].tolist() if pid not in rich_pids]
        rich_pids.extend(extra[: limit_patients - len(rich_pids)])

    manifest = []
    total_fields = 0
    extracted_exact = 0

    for idx, pid in enumerate(rich_pids, start=1):
        pr = patients[patients["Id"] == pid].iloc[0]
        p_obs = obs[(obs["PATIENT"] == pid) & obs["CODE"].isin(LAB_CODES.keys()) & obs["val_num"].notna()].sort_values("DATE")
        latest_labs = {}
        for code, (label, unit) in LAB_CODES.items():
            sub = p_obs[p_obs["CODE"] == code]
            if not sub.empty:
                r = sub.iloc[-1]
                latest_labs[code] = {
                    "label": label,
                    "value": round(float(r["val_num"]), 2),
                    "unit": unit,
                    "date": str(r["DATE"])[:10],
                }

        p_conds = conds[conds["PATIENT"] == pid]["DESCRIPTION"].dropna().unique().tolist()[:5]
        p_meds = meds[meds["PATIENT"] == pid]["DESCRIPTION"].dropna().unique().tolist()[:5]

        gt = {
            "report_id": f"SYN-RPT-{idx:03d}",
            "patient_id": pid,
            "gender": str(pr["GENDER"]),
            "birthdate": str(pr["BIRTHDATE"])[:10],
            "labs": latest_labs,
            "conditions": p_conds,
            "medications": p_meds,
        }

        pdf_path = OUT_DIR / f"report_{idx:03d}_{pid[:8]}.pdf"
        json_path = OUT_DIR / f"report_{idx:03d}_{pid[:8]}.json"

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(0, 10, f"HealthVerse AI - Synthetic Lab & Clinical Summary ({gt['report_id']})", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"Synthetic Patient ID: {pid} | Gender: {gt['gender']} | DOB: {gt['birthdate']}", ln=True)
        pdf.cell(0, 6, "Notice: Synthea-derived synthetic educational report. Not a real clinical record.", ln=True)
        pdf.ln(4)

        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Page 1: Vital Signs & Laboratory Results", ln=True)
        pdf.set_font("Helvetica", "", 10)
        for code, item in latest_labs.items():
            pdf.cell(0, 6, f"{item['label']} [{code}]: {item['value']} {item['unit']} (Date: {item['date']})", ln=True)

        pdf.add_page()
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Page 2: Recorded Conditions & Medications", ln=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, "Recorded Conditions:", ln=True)
        for c_desc in p_conds or ["None recorded"]:
            pdf.cell(0, 6, f"- {str(c_desc)[:85]}", ln=True)
        pdf.ln(3)
        pdf.cell(0, 6, "Recorded Medications:", ln=True)
        for m_desc in p_meds or ["None recorded"]:
            pdf.cell(0, 6, f"- {str(m_desc)[:85]}", ln=True)

        pdf.output(str(pdf_path))
        json_path.write_text(json.dumps(gt, indent=2), encoding="utf-8")

        # Verify extraction roundtrip
        pages = [p.extract_text() or "" for p in PdfReader(str(pdf_path)).pages]
        full_text = "\n".join(pages)
        for code, item in latest_labs.items():
            total_fields += 1
            m = re.search(rf"\[{re.escape(code)}\]:\s*([-+]?\d+(?:\.\d+)?)", full_text)
            if m and abs(float(m.group(1)) - item["value"]) < 1e-2:
                extracted_exact += 1

        manifest.append({"pdf": pdf_path.name, "ground_truth": json_path.name, "patient_id": pid, "lab_count": len(latest_labs)})

    eval_report = {
        "reports_generated": len(manifest),
        "total_ground_truth_labs": total_fields,
        "exact_numeric_extractions": extracted_exact,
        "numeric_extraction_accuracy": round(extracted_exact / total_fields, 4) if total_fields else 0.0,
        "output_dir": str(OUT_DIR.relative_to(ROOT)),
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps({"summary": eval_report, "files": manifest}, indent=2), encoding="utf-8")
    (ART_DIR / "passport_eval.json").write_text(json.dumps(eval_report, indent=2), encoding="utf-8")
    print("Generated synthetic reports:", json.dumps(eval_report, indent=2))
    return eval_report


if __name__ == "__main__":
    generate_synthetic_reports()
