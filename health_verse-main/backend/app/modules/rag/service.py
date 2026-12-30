"""RAG service delegating parsing, retrieval, lab verification, and grounded bilingual summaries to ml.rag."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from fastapi import HTTPException

from backend.app.core.config import ROOT_DIR
from backend.app.core.database import db
from backend.app.core.security import log_audit
from backend.app.repositories.mongo_repo import clean, get_patient_or_404
from ml.rag.document_parser import extract_pdf_pages, extract_structured_labs
from ml.rag.generation import grounded_qa, summarize_document


def save_uploaded_pdf(pid: str, filename: str, raw_bytes: bytes) -> dict:
    get_patient_or_404(pid)
    if not raw_bytes.startswith(b"%PDF-"):
        raise HTTPException(400, "Choose a valid PDF")
    try:
        pages = extract_pdf_pages(raw_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid PDF") from exc
    if not any(p.strip() for p in pages):
        raise HTTPException(status_code=422, detail="No extractable text; scanned OCR required")

    if sum(len(page.encode("utf-8")) for page in pages) > 1_000_000:
        raise HTTPException(413, "The report contains too much text")
    extracted_labs = extract_structured_labs(pages)[:1000]
    ident = str(uuid.uuid4())
    db.documents.insert_one(
        {
            "id": ident,
            "patient": pid,
            "name": filename or "report.pdf",
            "pages": pages,
            "original_pdf": raw_bytes,
            "extracted_labs": extracted_labs,
            "labs_verified": False,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    return {"id": ident, "pages": len(pages), "extracted_labs": extracted_labs, "labs_verified": False}


def seed_sample_report_for_patient(pid: str) -> dict:
    """Load a generated Synthea synthetic PDF report into the patient's Health Passport for quick evaluation."""
    reports_dir = ROOT_DIR / "datasets" / "synthetic_reports"
    pdfs = sorted(reports_dir.glob("*.pdf"))
    if not pdfs:
        raise HTTPException(status_code=404, detail="No synthetic sample PDFs generated yet")
    # Prefer a report matching pid prefix if present, else the first available synthetic report
    match = next((p for p in pdfs if pid[:8] in p.name), pdfs[0])
    return save_uploaded_pdf(pid, match.name, match.read_bytes())


def verify_document_labs(doc_id: str, verified: bool, actor: dict | None) -> dict:
    doc = db.documents.find_one({"id": doc_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    labs = doc.get("extracted_labs", [])
    for item in labs:
        item["verified"] = verified
    now_iso = datetime.now(timezone.utc).isoformat()
    db.documents.update_one(
        {"id": doc_id},
        {"$set": {"extracted_labs": labs, "labs_verified": verified, "verified_at": now_iso}},
    )
    log_audit(db, actor, "verify_document_labs", "document", doc_id, details=f"verified={verified}")
    return {"id": doc_id, "labs_verified": verified, "extracted_labs": labs}


def list_patient_documents(pid: str) -> list[dict]:
    get_patient_or_404(pid)
    return clean(db.documents.find({"patient": pid}, {"_id": 0, "pages": 0, "original_pdf": 0}).sort("uploaded_at", -1))


def summarize_patient_document(doc: dict, language: str = "both") -> dict:
    return summarize_document(doc, language=language)


def query_patient_rag(pid: str, question: str) -> dict:
    get_patient_or_404(pid)
    docs = clean(db.documents.find({"patient": pid}, {"_id": 0, "original_pdf": 0}).limit(100))
    return grounded_qa(docs, question)
