"""Okapi BM25 over an inverted index (stdlib only).

The `Retriever`-style surface (`search(query, top_k)`) is deliberately small so a dense /
hybrid (pgvector + RRF) retriever can be dropped in behind the same tool.
"""

import math
import re
from collections import Counter, defaultdict

_TOKEN = re.compile(r"[a-z0-9_]{2,}")


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class BM25Index:
    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.n = len(documents)
        self.doc_len = [len(d) for d in documents]
        self.avgdl = (sum(self.doc_len) / self.n) if self.n else 0.0
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for doc_id, tokens in enumerate(documents):
            for term, tf in Counter(tokens).items():
                self.postings[term].append((doc_id, tf))

    def _idf(self, term: str) -> float:
        df = len(self.postings.get(term, ()))
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    def search(self, query_tokens: list[str], top_k: int = 5) -> list[tuple[int, float]]:
        scores: dict[int, float] = defaultdict(float)
        for term in set(query_tokens):
            idf = self._idf(term)
            for doc_id, tf in self.postings.get(term, ()):
                norm = 1 - self.b + self.b * self.doc_len[doc_id] / (self.avgdl or 1)
                scores[doc_id] += idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        return ranked[:top_k]
