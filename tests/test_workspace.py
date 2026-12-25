import os

import pytest

from devtools_mcp.errors import InvalidInputError, PermissionDeniedError
from devtools_mcp.services.workspace import Workspace


def make_tree(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def handler():\n    return 'Hello World'\n")
    (tmp_path / "notes.txt").write_text("hello again\n")
    (tmp_path / ".env").write_text("API_KEY=supersecret\n")
    (tmp_path / "key.pem").write_text("-----BEGIN PRIVATE KEY-----\n")
    (tmp_path / "blob.bin").write_bytes(b"\x00\x01hello")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.js").write_text("hello from deps")
    return Workspace(tmp_path)


def test_search_finds_matches_and_skips_unsafe_files(tmp_path):
    ws = make_tree(tmp_path)
    res = ws.search("hello")
    paths = {m["path"] for m in res.matches}
    assert paths == {"src/app.py", "notes.txt"}


def test_search_never_returns_secrets(tmp_path):
    ws = make_tree(tmp_path)
    assert ws.search("supersecret").matches == []
    assert ws.search("PRIVATE KEY").matches == []


def test_search_glob_and_limits(tmp_path):
    ws = make_tree(tmp_path)
    assert {m["path"] for m in ws.search("hello", path_glob="src/*.py").matches} == {"src/app.py"}
    assert ws.search("hello", max_results=1).truncated is True


def test_search_rejects_bad_queries(tmp_path):
    ws = make_tree(tmp_path)
    for bad in ("", "x" * 201, "a\nb"):
        with pytest.raises(InvalidInputError):
            ws.search(bad)


def test_read_file_line_numbers_and_ranges(tmp_path):
    ws = make_tree(tmp_path)
    out = ws.read_file("src/app.py", 2, 2)
    assert out["content"] == "2:     return 'Hello World'" and out["total_lines"] == 2


@pytest.mark.parametrize("bad", ["../etc/passwd", "/etc/passwd", "src/../../x"])
def test_path_traversal_blocked(tmp_path, bad):
    ws = make_tree(tmp_path)
    with pytest.raises(PermissionDeniedError):
        ws.read_file(bad)


def test_symlink_escape_blocked(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("top secret")
    root = tmp_path / "root"
    root.mkdir()
    try:
        os.symlink(outside / "secret.txt", root / "link.txt")
    except OSError:
        pytest.skip("symlinks need Developer Mode or admin on Windows")
    ws = Workspace(root)
    with pytest.raises(PermissionDeniedError):
        ws.read_file("link.txt")
    assert ws.search("top secret").matches == []


def test_sensitive_and_binary_files_not_readable(tmp_path):
    ws = make_tree(tmp_path)
    with pytest.raises(PermissionDeniedError):
        ws.read_file(".env")
    with pytest.raises(InvalidInputError):
        ws.read_file("blob.bin")
