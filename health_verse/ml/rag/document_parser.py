"""PDF parsing and structured laboratory measurement extraction."""

from __future__ import annotations

import io
import re
from pypdf import PdfReader

LAB_REGEXES = [
    ("Systolic Blood Pressure", "8480-6", "mmHg", r"(?:Systolic Blood Pressure(?:\s*\[8480-6\])?:?\s*)([-+]?\d+(?:\.\d+)?)"),
    ("Diastolic Blood Pressure", "8462-4", "mmHg", r"(?:Diastolic Blood Pressure(?:\s*\[8462-4\])?:?\s*)([-+]?\d+(?:\.\d+)?)"),
    ("Heart Rate", "8867-4", "/min", r"(?:Heart Rate(?:\s*\[8867-4\])?:?\s*)([-+]?\d+(?:\.\d+)?)"),
    ("BMI", "39156-5", "kg/m2", r"(?:Body Mass Index \(BMI\)|BMI)(?:\s*\[39156-5\])?:?\s*([-+]?\d+(?:\.\d+)?)"),
    ("Glucose", "2339-0", "mg/dL", r"(?:Glucose(?:\s*\[2339-0\])?:?\s*)([-+]?\d+(?:\.\d+)?)"),
    ("Hemoglobin A1c", "4548-4", "%", r"(?:Hemoglobin A1c|HbA1c)(?:\s*\[4548-4\])?:?\s*([-+]?\d+(?:\.\d+)?)"),
    ("Total Cholesterol", "2093-3", "mg/dL", r"(?:Total Cholesterol(?:\s*\[2093-3\])?:?\s*)([-+]?\d+(?:\.\d+)?)"),
    ("HDL Cholesterol", "2085-9", "mg/dL", r"(?:HDL Cholesterol(?:\s*\[2085-9\])?:?\s*)([-+]?\d+(?:\.\d+)?)"),
    ("LDL Cholesterol", "18262-6", "mg/dL", r"(?:LDL Cholesterol(?:\s*\[18262-6\])?:?\s*)([-+]?\d+(?:\.\d+)?)"),
    ("Triglycerides", "2571-8", "mg/dL", r"(?:Triglycerides(?:\s*\[2571-8\])?:?\s*)([-+]?\d+(?:\.\d+)?)"),
]


def extract_pdf_pages(raw_bytes: bytes) -> list[str]:
    return [p.extract_text() or "" for p in PdfReader(io.BytesIO(raw_bytes)).pages]


def extract_structured_labs(pages: list[str]) -> list[dict]:
    findings: list[dict] = []
    for page_idx, text in enumerate(pages, start=1):
        for label, code, unit, pattern in LAB_REGEXES:
            for m in re.finditer(pattern, text, flags=re.IGNORECASE):
                findings.append(
                    {
                        "label": label,
                        "code": code,
                        "value": float(m.group(1)),
                        "unit": unit,
                        "page": page_idx,
                        "verified": False,
                    }
                )
    return findings
