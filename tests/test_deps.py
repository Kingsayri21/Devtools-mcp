from devtools_mcp.services import deps

REQ = """
# comment
requests==2.31.0
flask>=2.0  # loose
numpy[extra]==1.26.4 ; python_version >= "3.9"
-r other.txt
git+https://github.com/x/y.git
"""


def test_parse_requirements():
    found = {d.name: d for d in deps.parse_requirements(REQ, "requirements.txt")}
    assert set(found) == {"requests", "flask", "numpy"}
    assert found["requests"].version == "2.31.0"
    assert found["flask"].version is None
    assert found["numpy"].version == "1.26.4"


def test_parse_pyproject():
    text = (
        '[project]\nname="x"\ndependencies=["httpx==0.27.0","pydantic>=2"]\n'
        '[project.optional-dependencies]\ndev=["pytest==8.0.0"]\n'
    )
    found = {d.name: d for d in deps.parse_pyproject(text, "pyproject.toml")}
    assert found["httpx"].version == "0.27.0" and found["pydantic"].version is None
    assert found["pytest"].dev is True


def test_parse_package_json():
    text = '{"dependencies":{"left-pad":"1.3.0","react":"^18.2.0"},"devDependencies":{"jest":"29.7.0"}}'
    found = {d.name: d for d in deps.parse_package_json(text, "package.json")}
    assert found["left-pad"].version == "1.3.0"
    assert found["react"].version is None
    assert found["jest"].dev is True and found["jest"].ecosystem == "npm"


def test_discover_reads_manifests(tmp_path):
    (tmp_path / "requirements.txt").write_text("requests==2.31.0\n")
    (tmp_path / "package.json").write_text('{"dependencies":{"a":"1.0.0"}}')
    names = {d.name for d in deps.discover(tmp_path, tmp_path)}
    assert names == {"requests", "a"}
