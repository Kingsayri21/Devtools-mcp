"""Reciprocal Rank Fusion: combine rankings without needing comparable scores."""

from collections import defaultdict
from collections.abc import Sequence


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[int]], k: int = 60
) -> list[tuple[int, float]]:
    """Each ranking is a best-first list of document ids. Returns (id, fused score), best first.

    score(d) = sum over rankings of 1 / (k + rank), rank starting at 1. Ties break by lower id.
    """
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
