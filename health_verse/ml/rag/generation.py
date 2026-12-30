"""Grounded bilingual (English + Telugu) summary and citation-backed Q&A generation."""

from __future__ import annotations

from ml.rag.document_parser import extract_structured_labs
from ml.rag.retrieval import retrieve_grounded_chunks


def grounded_qa(docs: list[dict], question: str) -> dict:
    sources = retrieve_grounded_chunks(docs, question)
    if not sources:
        return {
            "answer": "Abstained: insufficient grounded evidence in uploaded documents to answer this question.",
            "abstained": True,
            "sources": [],
        }
    bullet_lines = [f"- [{s['document']}, p.{s['page']}] {s['excerpt']}" for s in sources[:3]]
    return {
        "answer": "Grounded findings extracted directly from authorized documents (no fabricated interpretation):\n"
        + "\n".join(bullet_lines),
        "abstained": False,
        "sources": sources,
    }


def summarize_document(doc: dict, language: str = "both") -> dict:
    pages = doc.get("pages", [])
    labs = extract_structured_labs(pages)
    doc_name = doc.get("name", "uploaded_report.pdf")

    if not labs and not any(p.strip() for p in pages):
        return {
            "document": doc_name,
            "abstained": True,
            "summary_en": "No extractable clinical measurements found in this document.",
            "summary_te": "ఈ పత్రంలో గుర్తించదగిన వైద్య కొలతలు లభించలేదు.",
            "extracted_labs": [],
            "citations": [],
        }

    en_lines = [f"Summary grounded strictly in {doc_name} ({len(pages)} page(s)):"]
    te_lines = [f"{doc_name} ({len(pages)} పేజీలు) ఆధారంగా సారాంశం:"]
    citations = []

    if labs:
        for item in labs:
            en_lines.append(f"- {item['label']}: {item['value']} {item['unit']} [p.{item['page']}]")
            te_lines.append(f"- {item['label']}: {item['value']} {item['unit']} [పేజీ {item['page']}]")
            citations.append(
                {"document": doc_name, "page": item["page"], "claim": f"{item['label']} = {item['value']} {item['unit']}"}
            )
    else:
        snippet = next((p.strip()[:280] for p in pages if p.strip()), "")
        en_lines.append(f"- Text excerpt [p.1]: {snippet}")
        te_lines.append(f"- పత్రం సారాంశం [పేజీ 1]: {snippet}")
        citations.append({"document": doc_name, "page": 1, "claim": snippet[:120]})

    en_lines.append("Note: Decision-support summary only; verify values with a licensed clinician.")
    te_lines.append("గమనిక: ఇది కేవలం సహాయక సారాంశం మాత్రమే; వైద్య నిర్ధారణ కోసం డాక్టర్‌ను సంప్రదించండి.")

    out: dict = {
        "document": doc_name,
        "abstained": False,
        "extracted_labs": labs,
        "citations": citations,
    }
    if language in {"en", "both"}:
        out["summary_en"] = "\n".join(en_lines)
    if language in {"te", "both"}:
        out["summary_te"] = "\n".join(te_lines)
    return out
