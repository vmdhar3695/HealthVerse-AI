"""Evaluate numeric extraction, grounded citation rate, faithfulness, and abstention on synthetic reports."""

from __future__ import annotations

import json
import re
from pypdf import PdfReader

from ml.common.paths import ARTIFACTS_DIR, SYNTHETIC_REPORTS_DIR
from ml.rag.generation import grounded_qa


def evaluate_synthetic_rag() -> dict:
    pdfs = sorted(SYNTHETIC_REPORTS_DIR.glob("*.pdf"))
    total_fields = 0
    extracted_exact = 0
    answered_ok = 0
    abstained_ok = 0
    claim_rates: list[float] = []

    for pdf_path in pdfs:
        gt_path = pdf_path.with_suffix(".json")
        if not gt_path.exists():
            continue
        gt = json.loads(gt_path.read_text(encoding="utf-8"))
        pages = [p.extract_text() or "" for p in PdfReader(str(pdf_path)).pages]
        full_text = "\n".join(pages)
        for code, item in gt.get("labs", {}).items():
            total_fields += 1
            m = re.search(rf"\[{re.escape(code)}\]:\s*([-+]?\d+(?:\.\d+)?)", full_text)
            if m and abs(float(m.group(1)) - item["value"]) < 1e-2:
                extracted_exact += 1

        doc_obj = {"name": pdf_path.name, "pages": pages}
        res_ok = grounded_qa([doc_obj], "Blood Pressure or Cholesterol")
        if not res_ok["abstained"]:
            answered_ok += 1
            claim_rates.append(res_ok["faithfulness"]["claim_support_rate"])
        if grounded_qa([doc_obj], "What is the patient's MRI knee cartilage score?")["abstained"]:
            abstained_ok += 1

    n = len(pdfs) or 1
    report = {
        "reports_evaluated": len(pdfs),
        "total_ground_truth_labs": total_fields,
        "exact_numeric_extractions": extracted_exact,
        "numeric_extraction_accuracy": round(extracted_exact / total_fields, 4) if total_fields else 0.0,
        "answerable_citation_rate": round(answered_ok / n, 4),
        "mean_claim_support_rate": round(sum(claim_rates) / len(claim_rates), 4) if claim_rates else 0.0,
        "unanswerable_abstention_rate": round(abstained_ok / n, 4),
    }
    (ARTIFACTS_DIR / "passport_eval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(evaluate_synthetic_rag(), indent=2))
