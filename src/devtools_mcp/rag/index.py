"""Documentation index: chunking + BM25 + embeddings, searched by keyword, meaning, or both."""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from array import array
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from devtools_mcp.errors import DevToolsError, InvalidInputError
from devtools_mcp.rag.bm25 import BM25Index, tokenize
from devtools_mcp.rag.chunker import Chunk, chunk_text
from devtools_mcp.rag.embeddings import Embedder, HashingEmbedder
from devtools_mcp.rag.fusion import reciprocal_rank_fusion
from devtools_mcp.rag.vector import VectorIndex, to_vector
from devtools_mcp.services.workspace import SKIP_DIRS, is_binary_head, is_sensitive

logger = logging.getLogger(__name__)

Mode = Literal["hybrid", "keyword", "semantic"]
MODES: tuple[str, ...] = ("hybrid", "keyword", "semantic")
DOC_EXTENSIONS = frozenset({".md", ".mdx", ".rst", ".txt"})
_RECHECK_SECONDS = 5.0
_EMBED_BATCH = 64


@dataclass(frozen=True)
class _Snapshot:
    chunks: list[Chunk]
    bm25: BM25Index
    vectors: VectorIndex


class DocsIndex:
    def __init__(
        self,
        root: Path,
        *,
        embedder: Embedder | None = None,
        max_files: int = 2000,
        max_file_bytes: int = 1_000_000,
        max_chunks: int = 20_000,
    ) -> None:
        self.root = root.resolve()
        self.embedder: Embedder = embedder or HashingEmbedder()
        self.max_files = max_files
        self.max_file_bytes = max_file_bytes
        self.max_chunks = max_chunks
        self.truncated = False
        self._snapshot: _Snapshot | None = None
        self._signature: tuple[int, int, int] | None = None
        self._checked_at = 0.0
        self._vec_cache: dict[str, array[float]] = {}  # sha256(text) -> vector, survives rebuilds
        self._lock = threading.Lock()

    # --- file discovery ------------------------------------------------------------------
    def _files(self) -> list[Path]:
        found: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(self.root, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for name in sorted(filenames):
                p = Path(dirpath) / name
                if (
                    p.suffix.lower() in DOC_EXTENSIONS
                    and not p.is_symlink()
                    and not is_sensitive(name)
                ):
                    found.append(p)
                    if len(found) >= self.max_files:
                        return found
        return found

    @staticmethod
    def _compute_signature(files: list[Path]) -> tuple[int, int, int]:
        mtimes, sizes = 0, 0
        for f in files:
            st = f.stat()
            mtimes = max(mtimes, st.st_mtime_ns)
            sizes += st.st_size
        return len(files), mtimes, sizes

    # --- building ------------------------------------------------------------------------
    def refresh(self, *, force: bool = False) -> None:
        """Rebuild if the docs changed (checked at most every few seconds). Thread-safe."""
        with self._lock:
            now = time.monotonic()
            if (
                not force
                and self._snapshot is not None
                and now - self._checked_at < _RECHECK_SECONDS
            ):
                return
            self._checked_at = now
            files = self._files()
            sig = self._compute_signature(files)
            if not force and sig == self._signature and self._snapshot is not None:
                return
            self._rebuild(files)
            self._signature = sig

    def _rebuild(self, files: list[Path]) -> None:
        chunks: list[Chunk] = []
        self.truncated = False
        for f in files:
            if f.stat().st_size > self.max_file_bytes:
                continue
            data = f.read_bytes()
            if is_binary_head(data[:1024]):
                continue
            rel = f.relative_to(self.root).as_posix()
            for chunk in chunk_text(data.decode("utf-8", "ignore"), rel):
                if len(chunks) >= self.max_chunks:
                    self.truncated = True
                    break
                chunks.append(chunk)
            if self.truncated:
                logger.warning("docs_index_truncated", extra={"max_chunks": self.max_chunks})
                break

        texts = [f"{c.heading}\n{c.text}" for c in chunks]
        keys = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in texts]

        missing: dict[str, str] = {}
        for key, text in zip(keys, texts, strict=True):
            if key not in self._vec_cache and key not in missing:
                missing[key] = text
        items = list(missing.items())
        for i in range(0, len(items), _EMBED_BATCH):
            batch = items[i : i + _EMBED_BATCH]
            vectors = self.embedder.embed_documents([t for _, t in batch])
            for (key, _), vec in zip(batch, vectors, strict=True):
                self._vec_cache[key] = to_vector(vec)
        live = set(keys)
        self._vec_cache = {k: v for k, v in self._vec_cache.items() if k in live}

        self._snapshot = _Snapshot(  # replaced atomically so readers never see a mixed state
            chunks=chunks,
            bm25=BM25Index([tokenize(t) for t in texts]),
            vectors=VectorIndex([self._vec_cache[k] for k in keys]),
        )

    # --- searching -----------------------------------------------------------------------
    def search(self, query: str, top_k: int = 5, mode: str = "hybrid") -> list[dict[str, Any]]:
        if not query.strip() or len(query) > 300:
            raise InvalidInputError("Query must be 1-300 characters.")
        if mode not in MODES:
            raise InvalidInputError("mode must be one of: hybrid, keyword, semantic.")
        self.refresh()
        snap = self._snapshot
        if snap is None:
            raise DevToolsError("Documentation index is unavailable.")

        top_k = max(1, min(top_k, 20))
        depth = max(top_k * 4, 20)
        bm25_hits = snap.bm25.search(tokenize(query), depth) if mode != "semantic" else []
        vec_hits: list[tuple[int, float]] = []
        if mode != "keyword" and len(snap.vectors):
            vec_hits = snap.vectors.search(
                self.embedder.embed_query(query), depth, self.embedder.min_similarity
            )

        bm25_rank = {doc: r for r, (doc, _) in enumerate(bm25_hits, start=1)}
        vec_rank = {doc: r for r, (doc, _) in enumerate(vec_hits, start=1)}
        if mode == "keyword":
            ranked = bm25_hits
        elif mode == "semantic":
            ranked = vec_hits
        else:
            ranked = reciprocal_rank_fusion([[d for d, _ in bm25_hits], [d for d, _ in vec_hits]])

        return [
            {
                "source": snap.chunks[doc].source,
                "heading": snap.chunks[doc].heading,
                "line": snap.chunks[doc].start_line,
                "score": round(score, 4),
                "bm25_rank": bm25_rank.get(doc),
                "vector_rank": vec_rank.get(doc),
                "snippet": snap.chunks[doc].text[:500],
            }
            for doc, score in ranked[:top_k]
        ]

    def list_sources(self) -> list[str]:
        return [f.relative_to(self.root).as_posix() for f in self._files()]
