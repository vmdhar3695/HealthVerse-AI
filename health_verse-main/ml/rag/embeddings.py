"""Lexical and character n-gram vectorization helpers for offline grounded retrieval."""

from __future__ import annotations

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def hybrid_similarity(texts: list[str], query: str) -> list[float]:
    try:
        vec_word = TfidfVectorizer(ngram_range=(1, 2), stop_words="english").fit_transform(texts + [query])
        s_word = cosine_similarity(vec_word[-1], vec_word[:-1])[0]
    except ValueError:
        s_word = [0.0] * len(texts)

    try:
        vec_char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(texts + [query])
        s_char = cosine_similarity(vec_char[-1], vec_char[:-1])[0]
    except ValueError:
        s_char = [0.0] * len(texts)

    return [0.7 * float(w) + 0.3 * float(c) for w, c in zip(s_word, s_char)]
