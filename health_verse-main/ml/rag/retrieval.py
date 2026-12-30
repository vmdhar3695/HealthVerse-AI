"""Patient-isolated hybrid lexical + char n-gram retrieval with Reciprocal Rank Fusion (RRF)."""

from __future__ import annotations

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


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

    texts = [c[2] for c in chunks]
    try:
        vec_word = TfidfVectorizer(ngram_range=(1, 2), stop_words="english").fit_transform(texts + [question])
        s_word = [float(x) for x in cosine_similarity(vec_word[-1], vec_word[:-1])[0]]
    except ValueError:
        s_word = [0.0] * len(chunks)

    try:
        vec_char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(texts + [question])
        s_char = [float(x) for x in cosine_similarity(vec_char[-1], vec_char[:-1])[0]]
    except ValueError:
        s_char = [0.0] * len(chunks)

    # Reciprocal Rank Fusion (k=60) + lexical floor check
    order_w = sorted(range(len(chunks)), key=lambda i: s_word[i], reverse=True)
    order_c = sorted(range(len(chunks)), key=lambda i: s_char[i], reverse=True)
    rank_w = {idx: r + 1 for r, idx in enumerate(order_w)}
    rank_c = {idx: r + 1 for r, idx in enumerate(order_c)}

    rrf_scores = []
    for i in range(len(chunks)):
        lex = 0.7 * s_word[i] + 0.3 * s_char[i]
        rrf = (1.0 / (60 + rank_w[i])) + (1.0 / (60 + rank_c[i]))
        rrf_scores.append((i, lex, rrf))

    rrf_scores.sort(key=lambda item: (item[1] >= min_score, item[2], item[1]), reverse=True)
    return [
        {
            "document": chunks[i][0],
            "page": chunks[i][1],
            "score": round(lex, 4),
            "rrf_score": round(rrf, 5),
            "excerpt": chunks[i][2][:600],
        }
        for i, lex, rrf in rrf_scores[:top_k]
        if lex >= min_score
    ]
