"""Exact (brute-force) cosine search over normalized vectors, stored compactly as float32.

Fine up to tens of thousands of chunks; a pgvector/ANN backend can replace it behind the same
``search`` signature when corpora get larger.
"""

from __future__ import annotations

import heapq
from array import array
from collections.abc import Sequence
from operator import mul


def to_vector(values: Sequence[float]) -> array[float]:
    return array("f", values)


class VectorIndex:
    def __init__(self, vectors: list[array[float]]) -> None:
        self._vectors = vectors
        self._dim = len(vectors[0]) if vectors else 0

    def __len__(self) -> int:
        return len(self._vectors)

    def search(
        self, query: Sequence[float], top_k: int, min_similarity: float = 0.0
    ) -> list[tuple[int, float]]:
        if not self._vectors:
            return []
        q = to_vector(query)
        if len(q) != self._dim:
            raise ValueError(f"query has {len(q)} dimensions, index has {self._dim}")
        scored = ((sum(map(mul, q, v)), i) for i, v in enumerate(self._vectors))
        best = heapq.nlargest(top_k, scored, key=lambda t: (t[0], -t[1]))
        return [(i, float(s)) for s, i in best if s > min_similarity]
