from pathlib import Path

import pytest

from devtools_mcp.errors import InvalidInputError
from devtools_mcp.services.testrunner import build_docker_command, validate_selector


def test_command_has_all_isolation_flags():
    cmd = build_docker_command(
        source_dir=Path("/srv/proj"),
        image="python:3.12-slim",
        container_name="c1",
        selector="tests/test_a.py::t",
    )
    joined = " ".join(cmd)
    for flag in (
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "--pids-limit 256",
        "no-new-privileges",
        "--user 65534:65534",
        "/srv/proj:/work:ro",
    ):
        assert flag in joined
    assert cmd[-1] == "tests/test_a.py::t"
    assert "--privileged" not in cmd and "docker.sock" not in joined
    assert "/sandbox-tmp:rw,size=64m" in cmd
    assert "/tmp:" not in cmd


@pytest.mark.parametrize("bad", ["--rootdir=/", "-k x", "a b", "x;rm -rf /", "$(id)", "a" * 201])
def test_selector_injection_rejected(bad):
    with pytest.raises(InvalidInputError):
        validate_selector(bad)


def test_selector_accepts_node_ids():
    assert validate_selector("tests/test_a.py::TestX::test_y[param-1]") is not None
    assert validate_selector(None) is None
