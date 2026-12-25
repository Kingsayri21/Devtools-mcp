"""Heading-aware text chunker for markdown/rst/plain docs (stdlib only)."""

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


@dataclass(frozen=True)
class Chunk:
    source: str
    heading: str
    text: str
    start_line: int


def chunk_text(text: str, source: str, max_chars: int = 1200) -> list[Chunk]:
    chunks: list[Chunk] = []
    heading = ""
    buf: list[str] = []
    size = 0
    start = 1

    def flush() -> None:
        nonlocal buf, size
        body = "\n".join(buf).strip()
        if body:
            chunks.append(Chunk(source, heading, body, start))
        buf, size = [], 0

    for lineno, raw in enumerate(text.splitlines(), start=1):
        m = _HEADING.match(raw)
        if m:
            flush()
            heading = m.group(2)
            start = lineno
        pieces = [raw[i : i + max_chars] for i in range(0, len(raw), max_chars)] or [""]
        for piece in pieces:
            if buf and size + len(piece) + 1 > max_chars:
                flush()
                start = lineno
            if not buf:
                start = lineno
            buf.append(piece)
            size += len(piece) + 1
    flush()
    return chunks
