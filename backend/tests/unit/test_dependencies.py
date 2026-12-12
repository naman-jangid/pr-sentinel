import json

from app.analysis.dependencies import (
    diff_dependencies,
    is_supported_dependency_file,
    parse_package_lock,
    parse_pyproject,
    parse_requirements,
)


def _pkg(deps: dict[str, str], dev: dict[str, str] | None = None) -> str:
    return json.dumps({"name": "app", "dependencies": deps, "devDependencies": dev or {}})


def _lock(packages: dict[str, dict[str, object]]) -> str:
    return json.dumps({"lockfileVersion": 3, "packages": {"": {"name": "app"}, **packages}})


def test_npm_added_package_with_lockfile() -> None:
    base = {
        "package.json": _pkg({"left-pad": "^1.0.0"}),
        "package-lock.json": _lock({"node_modules/left-pad": {"version": "1.3.0"}}),
    }
    head = {"package.json": _pkg({"left-pad": "^1.0.0", "@scope/fmt": "^0.1.0"}),
            "package-lock.json": _lock({"node_modules/left-pad": {"version": "1.3.0"},
                                        "node_modules/@scope/fmt": {"version": "0.1.2"},
                                        "node_modules/@scope/fmt/node_modules/dep": {"version": "2.0.0"}})}  # fmt: skip
    changes, notes = diff_dependencies(base, head)
    assert notes == []
    by_name = {c.name: c for c in changes}
    assert set(by_name) == {"@scope/fmt", "dep"}
    fmt = by_name["@scope/fmt"]
    assert (fmt.change_type, fmt.new_version, fmt.is_direct, fmt.ecosystem) == (
        "added",
        "0.1.2",
        True,
        "npm",
    )
    assert (fmt.manifest_path, fmt.lockfile_path) == ("package.json", "package-lock.json")
    assert by_name["dep"].is_direct is False


def test_npm_upgrade_downgrade_and_dev() -> None:
    base = {
        "web/package.json": _pkg({"a": "1"}, {"b": "2"}),
        "web/package-lock.json": _lock(
            {
                "node_modules/a": {"version": "1.2.0"},
                "node_modules/b": {"version": "2.10.0", "dev": True},
            }
        ),
    }
    head = {"web/package.json": _pkg({"a": "1"}, {"b": "2"}),
            "web/package-lock.json": _lock({"node_modules/a": {"version": "1.10.0"},
                                            "node_modules/b": {"version": "2.9.0", "dev": True}})}  # fmt: skip
    by_name = {c.name: c for c in diff_dependencies(base, head)[0]}
    assert by_name["a"].change_type == "upgraded"
    assert by_name["b"].change_type == "downgraded" and by_name["b"].is_dev


def test_lockfile_v1_and_hoisting() -> None:
    v1 = json.dumps(
        {
            "lockfileVersion": 1,
            "dependencies": {
                "x": {"version": "1.0.0", "dependencies": {"y": {"version": "2.0.0"}}}
            },
        }
    )
    assert set(parse_package_lock(v1, "package-lock.json")) == {"x", "y"}
    v3 = _lock(
        {
            "node_modules/z": {"version": "1.0.0"},
            "node_modules/a/node_modules/z": {"version": "0.5.0"},
        }
    )
    assert parse_package_lock(v3, "package-lock.json")["z"].version == "1.0.0"


def test_requirements_parsing_and_diff() -> None:
    text = "# comment\nrequests==2.31.0\nFlask_Login>=0.6 ; python_version>'3'\n-r other.txt\n-e .\ngit+https://x/y\n"
    direct, locked = parse_requirements(text, "requirements.txt")
    assert set(direct) == {"requests", "flask-login"}
    assert locked["requests"].version == "2.31.0" and "flask-login" not in locked
    assert parse_requirements("pytest==8\n", "requirements-dev.txt")[0]["pytest"].is_dev
    changes, _ = diff_dependencies({"requirements.txt": "requests==2.31.0\n"},
                                   {"requirements.txt": "requests==2.32.3\nurllib3==2.2.0\n"})  # fmt: skip
    assert {(c.name, c.change_type) for c in changes} == {
        ("requests", "upgraded"),
        ("urllib3", "added"),
    }


def test_pyproject_pep621_and_poetry() -> None:
    text = """
[project]
dependencies = ["httpx>=0.27", "Pydantic[email]==2.9.0"]
[project.optional-dependencies]
test = ["pytest>=8"]
[tool.poetry.dependencies]
python = "^3.12"
django = {version = "^5.0"}
[tool.poetry.group.dev.dependencies]
ruff = "^0.6"
"""
    deps = parse_pyproject(text, "pyproject.toml")
    assert set(deps) == {"httpx", "pydantic", "pytest", "django", "ruff"}
    assert deps["pytest"].is_dev and deps["ruff"].is_dev and not deps["django"].is_dev


def test_removed_and_unparseable() -> None:
    changes, notes = diff_dependencies(
        {"package.json": _pkg({"a": "1"})}, {"package.json": "{not json"}
    )
    assert notes == ["package.json: could not be parsed (JSONDecodeError)"]
    assert [(c.name, c.change_type) for c in changes] == [("a", "removed")]


def test_unchanged_is_not_reported_and_supported_names() -> None:
    same = {"package.json": _pkg({"a": "1"})}
    assert diff_dependencies(same, same)[0] == []
    assert is_supported_dependency_file("svc/requirements-dev.txt")
    assert is_supported_dependency_file("uv.lock") and not is_supported_dependency_file("yarn.lock")
