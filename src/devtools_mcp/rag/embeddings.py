"""Embedding backends behind one small interface.

- ``hashing`` (default): dependency-free, deterministic and offline. Word, bigram and character
  n-gram features are hashed into a fixed-size vector. It captures *lexical* similarity (typos,
  word forms, shared phrasing); it is NOT a semantic model and cannot match true synonyms.
- ``fastembed`` (opt-in extra): a real local ONNX embedding model (default BAAI/bge-small-en-v1.5)
  for genuine semantic matching. Weights are downloaded on first use.
"""

from __future__ import annotations

import math
import zlib
from collections import Counter
from threading import Lock
from typing import Any, Protocol

from devtools_mcp.errors import ConfigurationError
from devtools_mcp.rag.bm25 import tokenize

_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "if",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "we",
        "will",
        "with",
        "you",
        "your",
        "not",
        "can",
    ]
)


class Embedder(Protocol):
    name: str
    min_similarity: float  # cosine scores at or below this are dropped from semantic results

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class HashingEmbedder:
    name = "hashing"
    min_similarity = 0.05

    def __init__(self, dim: int = 512) -> None:
        if dim < 64:
            raise ValueError("dim must be at least 64")
        self.dim = dim

    def _add(self, vec: list[float], feature: str, weight: float) -> None:
        h = zlib.crc32(feature.encode("utf-8"))  # stable across processes (unlike hash())
        vec[h % self.dim] += weight if (h >> 16) & 1 else -weight

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = [t for t in tokenize(text) if t not in _STOP]
        for word, n in Counter(tokens).items():
            self._add(vec, "w:" + word, 1.0 + math.log(n))
        for (a, b), n in Counter(zip(tokens, tokens[1:], strict=False)).items():
            self._add(vec, f"b:{a} {b}", 0.6 * (1.0 + math.log(n)))
        grams: Counter[str] = Counter()
        for tok in tokens:
            if len(tok) >= 4:
                padded = f"<{tok}>"
                grams.update(padded[i : i + 3] for i in range(len(padded) - 2))
        for gram, n in grams.items():
            self._add(vec, "c:" + gram, 0.3 * (1.0 + math.log(n)))
        norm = math.sqrt(sum(x * x for x in vec))
        return [x / norm for x in vec] if norm else vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class FastEmbedEmbedder:
    name = "fastembed"
    min_similarity = 0.0  # modern sentence models compress scores; rely on rank, not a cutoff

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        try:
            import fastembed
        except ImportError as exc:
            raise ConfigurationError(
                "DEVTOOLS_EMBEDDER=fastembed requires: pip install 'devtools-mcp[embeddings]'"
            ) from exc
        self._module: Any = fastembed
        self.model_name = model_name
        self._model: Any = None
        self._lock = Lock()

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                self._model = self._module.TextEmbedding(model_name=self.model_name)
            return self._model

    @staticmethod
    def _floats(vectors: Any) -> list[list[float]]:
        return [[float(x) for x in v] for v in vectors]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        fn = getattr(model, "passage_embed", model.embed)
        return self._floats(fn(texts))

    def embed_query(self, text: str) -> list[float]:
        model = self._load()
        if hasattr(model, "query_embed"):
            return self._floats(model.query_embed(text))[0]
        return self._floats(model.embed([text]))[0]


def make_embedder(kind: str, model_name: str) -> Embedder:
    if kind == "hashing":
        return HashingEmbedder()
    if kind == "fastembed":
        return FastEmbedEmbedder(model_name)
    raise ConfigurationError(f"Unknown embedder: {kind!r}")
