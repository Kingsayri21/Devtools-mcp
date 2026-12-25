"""Sandboxed test execution via Docker.

Isolation: no network, read-only root FS and read-only source mount, non-root user, all
capabilities dropped, memory/CPU/PID limits, tmpfs scratch space, hard wall-clock timeout
(container is killed by name), truncated output.
"""

import asyncio
import re
import uuid
from pathlib import Path
from typing import Any

from devtools_mcp.errors import InvalidInputError, UpstreamError

_SELECTOR = re.compile(r"^[A-Za-z0-9_./:\[\]-]{1,200}$")
MAX_OUTPUT = 20_000
# Scratch space INSIDE the container (not a host path); bandit B108 is a false positive.
_CONTAINER_TMPFS = "/tmp:rw,size=64m"  # nosec B108  # noqa: S108


def validate_selector(selector: str | None) -> str | None:
    if selector is None or selector == "":
        return None
    if selector.startswith("-") or not _SELECTOR.fullmatch(selector):
        raise InvalidInputError("Invalid test selector.")
    return selector


def build_docker_command(
    *, source_dir: Path, image: str, container_name: str, selector: str | None
) -> list[str]:
    cmd = [
        "docker",
        "run",
        "--rm",
        "--name",
        container_name,
        "--network",
        "none",
        "--memory",
        "512m",
        "--memory-swap",
        "512m",
        "--cpus",
        "1",
        "--pids-limit",
        "256",
        "--read-only",
        "--tmpfs",
        _CONTAINER_TMPFS,
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        "65534:65534",
        "-e",
        "HOME=/tmp",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",  # noqa: S108
        "-v",
        f"{source_dir.as_posix()}:/work:ro",
        "-w",
        "/work",
        image,
        "python",
        "-m",
        "pytest",
        "-q",
        "-x",
        "-p",
        "no:cacheprovider",
    ]
    if selector:
        cmd.append(selector)
    return cmd


async def run_tests(
    *, source_dir: Path, image: str, timeout_seconds: int, selector: str | None
) -> dict[str, Any]:
    name = f"devtools-tests-{uuid.uuid4().hex[:12]}"
    cmd = build_docker_command(
        source_dir=source_dir,
        image=image,
        container_name=name,
        selector=validate_selector(selector),
    )
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )
    except FileNotFoundError as exc:
        raise UpstreamError("Docker is not available on this server.") from exc

    timed_out = False
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds)
    except TimeoutError:
        timed_out = True
        killer = await asyncio.create_subprocess_exec(
            "docker",
            "kill",
            name,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await killer.wait()
        proc.kill()
        out = b""
    text = out.decode("utf-8", "replace")
    return {
        "passed": (proc.returncode == 0) and not timed_out,
        "exit_code": proc.returncode,
        "timed_out": timed_out,
        "output_tail": text[-MAX_OUTPUT:],
    }
