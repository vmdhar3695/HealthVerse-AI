"""RAG service delegating parsing, retrieval, and grounded bilingual summaries to ml.rag."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from fastapi import HTTPException

from backend.app.core.database import db
from backend.app.repositories.mongo_repo import clean, get_patient_or_404
from ml.rag.document_parser import extract_pdf_pages, extract_structured_labs
from ml.rag.generation import grounded_qa, summarize_document


def save_uploaded_pdf(pid: str, filename: str, raw_bytes: bytes) -> dict:
    get_patient_or_404(pid)
    try:
        pages = extract_pdf_pages(raw_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid PDF") from exc
    if not any(p.strip() for p in pages):
        raise HTTPException(status_code=422, detail="No extractable text; scanned OCR required")

    extracted_labs = extract_structured_labs(pages)
    ident = str(uuid.uuid4())
    db.documents.insert_one(
        {
            "id": ident,
            "patient": pid,
            "name": filename or "report.pdf",
            "pages": pages,
            "extracted_labs": extracted_labs,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    return {"id": ident, "pages": len(pages), "extracted_labs": extracted_labs}


def list_patient_documents(pid: str) -> list[dict]:
    get_patient_or_404(pid)
    return clean(db.documents.find({"patient": pid}, {"_id": 0, "pages": 0}).sort("uploaded_at", -1))


def summarize_patient_document(doc: dict, language: str = "both") -> dict:
    return summarize_document(doc, language=language)


def query_patient_rag(pid: str, question: str) -> dict:
    get_patient_or_404(pid)
    docs = clean(db.documents.find({"patient": pid}, {"_id": 0}))
    return grounded_qa(docs, question)
