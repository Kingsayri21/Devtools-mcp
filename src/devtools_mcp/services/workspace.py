"""Safe, read-only access to a sandboxed directory tree (stdlib only).

Guarantees: no path escapes (including via symlinks), no secret-looking files, no binaries,
bounded file sizes, bounded scan counts and bounded output.
"""

import fnmatch
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devtools_mcp.errors import InvalidInputError, NotFoundError, PermissionDeniedError

SKIP_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        ".tox",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "dist",
        "build",
        ".idea",
        ".vscode",
    }
)
SENSITIVE_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa*",
    "id_ed25519*",
    "*.keystore",
    "credentials*",
    "*.kdbx",
    ".npmrc",
    ".pypirc",
    "secrets.*",
    ".netrc",
)
MAX_READ_LINES = 400
MAX_LINE_CHARS = 300


def is_sensitive(name: str) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatch(lowered, pat) for pat in SENSITIVE_PATTERNS)


def is_binary_head(head: bytes) -> bool:
    return b"\0" in head


@dataclass
class SearchResult:
    matches: list[dict[str, Any]] = field(default_factory=list)
    files_scanned: int = 0
    truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "matches": self.matches,
            "files_scanned": self.files_scanned,
            "truncated": self.truncated,
        }


class Workspace:
    def __init__(
        self, root: Path, *, max_file_bytes: int = 1_000_000, max_files: int = 5000
    ) -> None:
        self.root = root.resolve()
        if not self.root.is_dir():
            raise NotFoundError("Workspace root does not exist.")
        self.max_file_bytes = max_file_bytes
        self.max_files = max_files

    def resolve(self, rel: str) -> Path:
        if "\x00" in rel or len(rel) > 500:
            raise InvalidInputError("Invalid path.")
        target = (self.root / rel).resolve()  # resolves symlinks, so escapes are caught below
        if not target.is_relative_to(self.root):
            raise PermissionDeniedError("Path is outside the workspace.")
        return target

    def rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def _iter_files(self, base: Path, path_glob: str | None):  # type: ignore[no-untyped-def]
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d not in SKIP_DIRS and not os.path.islink(os.path.join(dirpath, d))
            )
            for name in sorted(filenames):
                full = Path(dirpath) / name
                if full.is_symlink() or is_sensitive(name):
                    continue
                if path_glob and not fnmatch.fnmatch(self.rel(full), path_glob):
                    continue
                yield full

    def search(
        self,
        query: str,
        *,
        path_glob: str | None = None,
        max_results: int = 30,
        case_sensitive: bool = False,
    ) -> SearchResult:
        if not query or len(query) > 200 or "\n" in query:
            raise InvalidInputError("Query must be 1-200 characters on a single line.")
        if path_glob is not None and (len(path_glob) > 100 or ".." in path_glob):
            raise InvalidInputError("Invalid path_glob.")
        max_results = max(1, min(max_results, 100))
        needle = query if case_sensitive else query.lower()
        result = SearchResult()

        for file in self._iter_files(self.root, path_glob):
            if result.files_scanned >= self.max_files:
                result.truncated = True
                break
            try:
                if file.stat().st_size > self.max_file_bytes:
                    continue
                with file.open("rb") as fh:
                    data = fh.read(self.max_file_bytes)
            except OSError:
                continue
            if is_binary_head(data[:1024]):
                continue
            result.files_scanned += 1
            for lineno, line in enumerate(data.decode("utf-8", "ignore").splitlines(), start=1):
                hay = line if case_sensitive else line.lower()
                if needle in hay:
                    result.matches.append(
                        {"path": self.rel(file), "line": lineno, "text": line[:MAX_LINE_CHARS]}
                    )
                    if len(result.matches) >= max_results:
                        result.truncated = True
                        return result
        return result

    def read_file(
        self, rel: str, start_line: int = 1, end_line: int | None = None
    ) -> dict[str, Any]:
        path = self.resolve(rel)
        if not path.is_file():
            raise NotFoundError("File not found.")
        if is_sensitive(path.name):
            raise PermissionDeniedError("Reading this kind of file is not allowed.")
        if path.stat().st_size > self.max_file_bytes:
            raise InvalidInputError("File is too large to read.")
        data = path.read_bytes()
        if is_binary_head(data[:1024]):
            raise InvalidInputError("Binary files cannot be read.")
        lines = data.decode("utf-8", "ignore").splitlines()
        start = max(1, start_line)
        end = min(end_line or start + MAX_READ_LINES - 1, start + MAX_READ_LINES - 1, len(lines))
        numbered = [f"{i}: {lines[i - 1][:MAX_LINE_CHARS]}" for i in range(start, end + 1)]
        return {
            "path": self.rel(path),
            "start_line": start,
            "end_line": end,
            "total_lines": len(lines),
            "content": "\n".join(numbered),
        }
