"""Rerank arXiv candidates by relevance to the topic.

Locally this uses the MS MARCO cross-encoder (sentence-transformers).
On small free-tier hosts that model (and torch) does not fit, so when
RERANK_MODE=light — or sentence_transformers is not installed — a
pure-Python TF-IDF cosine fallback over title + abstract is used instead.
Both paths return the same shape: papers sorted by relevance_score desc.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch import fetch_papers


MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "is", "it", "of", "on", "or", "that", "the", "this", "to", "using",
    "via", "we", "with",
}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOPWORDS and len(t) > 1]


def _rerank_light(topic: str, papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """TF-IDF cosine similarity between the topic and each title+abstract."""
    docs = [_tokens(f"{paper.get('title', '')} {paper.get('abstract', '')}") for paper in papers]
    query = _tokens(topic)
    if not query or not docs:
        return [{**paper, "relevance_score": 0.0} for paper in papers]

    doc_freq: Counter[str] = Counter()
    for doc in docs:
        doc_freq.update(set(doc))
    total = len(docs)

    def idf(term: str) -> float:
        return math.log((total + 1) / (doc_freq.get(term, 0) + 1)) + 1.0

    def vector(tokens: list[str]) -> dict[str, float]:
        counts = Counter(tokens)
        vec = {term: (1.0 + math.log(count)) * idf(term) for term, count in counts.items()}
        norm = math.sqrt(sum(value * value for value in vec.values())) or 1.0
        return {term: value / norm for term, value in vec.items()}

    query_vec = vector(query)
    ranked = []
    for paper, doc in zip(papers, docs, strict=True):
        doc_vec = vector(doc)
        score = sum(weight * doc_vec.get(term, 0.0) for term, weight in query_vec.items())
        ranked.append({**paper, "relevance_score": round(float(score), 4)})
    return sorted(ranked, key=lambda paper: paper["relevance_score"], reverse=True)


def rerank_papers(topic: str, papers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not papers:
        return []
    if os.getenv("RERANK_MODE", "").lower() == "light":
        return _rerank_light(topic, papers)
    try:
        from sentence_transformers import CrossEncoder
    except ImportError:
        return _rerank_light(topic, papers)
    model = CrossEncoder(MODEL_NAME)
    scores = model.predict([(topic, paper["abstract"]) for paper in papers], show_progress_bar=False)
    ranked = [{**paper, "relevance_score": round(float(score), 4)} for paper, score in zip(papers, scores, strict=True)]
    return sorted(ranked, key=lambda paper: paper["relevance_score"], reverse=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic")
    parser.add_argument("--max-results", type=int, default=5)
    arguments = parser.parse_args()
    papers = fetch_papers(arguments.topic, arguments.max_results)
    started = time.perf_counter()
    ranked = rerank_papers(arguments.topic, papers)
    elapsed = time.perf_counter() - started
    for paper in ranked:
        print(f"{paper['relevance_score']:8.4f}  {paper['arxiv_id']:15}  {paper['title']}")
    print(json.dumps(ranked, indent=2, ensure_ascii=True))
    print(f"RERANK_SECONDS={elapsed:.2f}")


if __name__ == "__main__":
    main()
