"""Dependency manifest parsing (stdlib) and OSV vulnerability lookup (httpx)."""

import json
import re
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from devtools_mcp.errors import InvalidInputError

_PY_REQ = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(.*)$")
_PINNED = re.compile(r"^==\s*([0-9][A-Za-z0-9.+!_-]*)$")
_NPM_EXACT = re.compile(r"^v?(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.+-]+)?)$")
_MAX_MANIFEST_BYTES = 1_000_000


@dataclass(frozen=True)
class Dependency:
    ecosystem: str  # OSV ecosystem name: "PyPI" or "npm"
    name: str
    spec: str
    version: str | None  # exact version if pinned, else None
    source: str
    dev: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_requirement_line(line: str, source: str, dev: bool = False) -> Dependency | None:
    line = line.split("#", 1)[0].split(";", 1)[0].strip()
    if not line or line.startswith(("-", "git+", "http://", "https://", ".", "/")):
        return None
    m = _PY_REQ.match(line)
    if not m:
        return None
    name, spec = m.group(1), m.group(2).strip()
    pinned = _PINNED.match(spec.replace(" ", ""))
    return Dependency("PyPI", name, spec or "*", pinned.group(1) if pinned else None, source, dev)


def parse_requirements(text: str, source: str) -> list[Dependency]:
    deps = (parse_requirement_line(line, source) for line in text.splitlines())
    return [d for d in deps if d]


def parse_pyproject(text: str, source: str) -> list[Dependency]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise InvalidInputError("pyproject.toml is not valid TOML.") from exc
    project = data.get("project", {})
    found: list[Dependency] = []
    for line in project.get("dependencies", []):
        if dep := parse_requirement_line(line, source):
            found.append(dep)
    for group in project.get("optional-dependencies", {}).values():
        for line in group:
            if dep := parse_requirement_line(line, source, dev=True):
                found.append(dep)
    return found


def parse_package_json(text: str, source: str) -> list[Dependency]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InvalidInputError("package.json is not valid JSON.") from exc
    found: list[Dependency] = []
    for key, dev in (("dependencies", False), ("devDependencies", True)):
        for name, spec in (data.get(key) or {}).items():
            exact = _NPM_EXACT.match(str(spec))
            found.append(
                Dependency("npm", name, str(spec), exact.group(1) if exact else None, source, dev)
            )
    return found


def discover(directory: Path, root: Path) -> list[Dependency]:
    """Parse the manifests directly inside `directory` (non-recursive)."""
    deps: list[Dependency] = []
    for entry in sorted(directory.iterdir()):
        if not entry.is_file() or entry.is_symlink() or entry.stat().st_size > _MAX_MANIFEST_BYTES:
            continue
        rel = entry.relative_to(root).as_posix()
        text = entry.read_text("utf-8", "ignore")
        if re.fullmatch(r"requirements[\w.-]*\.txt", entry.name):
            deps.extend(parse_requirements(text, rel))
        elif entry.name == "pyproject.toml":
            deps.extend(parse_pyproject(text, rel))
        elif entry.name == "package.json":
            deps.extend(parse_package_json(text, rel))
    return deps
