"""Patient-isolated citation-grounded retrieval with abstention threshold."""

from __future__ import annotations

from ml.rag.embeddings import hybrid_similarity


def retrieve_grounded_chunks(docs: list[dict], question: str, min_score: float = 0.08, top_k: int = 4) -> list[dict]:
    chunks = [
        (d["name"], i + 1, line.strip())
        for d in docs
        for i, page in enumerate(d.get("pages", []))
        for line in (page.splitlines() if page.strip() else [])
        if len(line.strip()) > 3
    ]
    if not chunks:
        chunks = [
            (d["name"], i + 1, page.strip())
            for d in docs
            for i, page in enumerate(d.get("pages", []))
            if page.strip()
        ]
    if not chunks:
        return []

    scores = hybrid_similarity([c[2] for c in chunks], question)
    ranked = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)
    return [
        {
            "document": chunks[i][0],
            "page": chunks[i][1],
            "score": round(scores[i], 4),
            "excerpt": chunks[i][2][:600],
        }
        for i in ranked[:top_k]
        if scores[i] >= min_score
    ]
