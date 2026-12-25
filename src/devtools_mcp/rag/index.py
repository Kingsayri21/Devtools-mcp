"""Documentation index: walks a docs directory, chunks, and serves BM25 search (stdlib only)."""

import os
import time
from pathlib import Path
from typing import Any

from devtools_mcp.errors import DevToolsError, InvalidInputError
from devtools_mcp.rag.bm25 import BM25Index, tokenize
from devtools_mcp.rag.chunker import Chunk, chunk_text
from devtools_mcp.services.workspace import SKIP_DIRS, is_binary_head, is_sensitive

DOC_EXTENSIONS = frozenset({".md", ".mdx", ".rst", ".txt"})
_RECHECK_SECONDS = 5.0


class DocsIndex:
    def __init__(
        self, root: Path, *, max_files: int = 2000, max_file_bytes: int = 1_000_000
    ) -> None:
        self.root = root.resolve()
        self.max_files = max_files
        self.max_file_bytes = max_file_bytes
        self._chunks: list[Chunk] = []
        self._bm25: BM25Index | None = None
        self._signature: tuple[int, int, int] | None = None
        self._checked_at = 0.0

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

    def _compute_signature(self, files: list[Path]) -> tuple[int, int, int]:
        mtimes, sizes = 0, 0
        for f in files:
            st = f.stat()
            mtimes = max(mtimes, st.st_mtime_ns)
            sizes += st.st_size
        return len(files), mtimes, sizes

    def _ensure_fresh(self) -> None:
        now = time.monotonic()
        if self._bm25 is not None and now - self._checked_at < _RECHECK_SECONDS:
            return
        self._checked_at = now
        files = self._files()
        sig = self._compute_signature(files)
        if sig == self._signature and self._bm25 is not None:
            return
        chunks: list[Chunk] = []
        for f in files:
            if f.stat().st_size > self.max_file_bytes:
                continue
            data = f.read_bytes()
            if is_binary_head(data[:1024]):
                continue
            rel = f.relative_to(self.root).as_posix()
            chunks.extend(chunk_text(data.decode("utf-8", "ignore"), rel))
        self._chunks = chunks
        self._bm25 = BM25Index([tokenize(f"{c.heading} {c.text}") for c in chunks])
        self._signature = sig

    def search(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        if not query.strip() or len(query) > 300:
            raise InvalidInputError("Query must be 1-300 characters.")
        self._ensure_fresh()
        if self._bm25 is None:  # unreachable after _ensure_fresh(); explicit instead of assert
            raise DevToolsError("Documentation index is unavailable.")
        top_k = max(1, min(top_k, 20))
        hits = self._bm25.search(tokenize(query), top_k)
        return [
            {
                "source": self._chunks[i].source,
                "heading": self._chunks[i].heading,
                "line": self._chunks[i].start_line,
                "score": round(score, 3),
                "snippet": self._chunks[i].text[:500],
            }
            for i, score in hits
        ]

    def list_sources(self) -> list[str]:
        return [f.relative_to(self.root).as_posix() for f in self._files()]
