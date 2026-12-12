from app.analysis.graph import build_graph
from app.analysis.tests_map import related_tests
from app.schemas.repo import SourceFile


def _s(path: str, text: str = "") -> SourceFile:
    return SourceFile(path=path, text=text)


def test_imports_within_depth_two_and_updated_flag() -> None:
    sources = [
        _s("app/core.py"),
        _s("app/mid.py", "import app.core\n"),
        _s("app/top.py", "import app.mid\n"),
        _s("tests/test_direct.py", "import app.core\n"),
        _s("tests/test_mid.py", "import app.mid\n"),
        _s("tests/test_top.py", "import app.top\n"),
    ]
    graph, _ = build_graph(sources)
    paths = {s.path for s in sources}
    result = related_tests(["app/core.py"], {"tests/test_direct.py"}, graph, paths)
    by_path = {r.path: r for r in result}
    assert set(by_path) == {"tests/test_direct.py", "tests/test_mid.py"}  # top is depth 3
    assert by_path["tests/test_direct.py"].updated
    assert not by_path["tests/test_mid.py"].updated
    assert by_path["tests/test_mid.py"].reason == "imports"


def test_naming_conventions() -> None:
    paths = {
        "pkg/foo.py",
        "tests/unit/test_foo.py",
        "foo_test.py",
        "web/bar.ts",
        "web/bar.test.ts",
        "web/__tests__/bar.tsx",
        "web/bar.spec.js",
        "tests/test_other.py",
    }
    sources = [_s(p) for p in paths]
    graph, _ = build_graph(sources)
    result = related_tests(["pkg/foo.py", "web/bar.ts"], set(), graph, paths)
    assert {(r.for_file, r.path) for r in result} == {
        ("pkg/foo.py", "tests/unit/test_foo.py"),
        ("pkg/foo.py", "foo_test.py"),
        ("web/bar.ts", "web/bar.test.ts"),
        ("web/bar.ts", "web/__tests__/bar.tsx"),
        ("web/bar.ts", "web/bar.spec.js"),
    }
    assert all(r.reason == "naming" for r in result)
