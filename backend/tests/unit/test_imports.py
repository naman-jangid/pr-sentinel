from app.analysis.graph import build_graph
from app.analysis.imports_js import build_index as js_index
from app.analysis.imports_js import extract_imports as js_imports
from app.analysis.imports_js import extract_specifiers, strip_comments
from app.analysis.imports_python import PythonIndex
from app.analysis.imports_python import build_index as py_index
from app.analysis.imports_python import extract_imports as py_imports
from app.schemas.repo import SourceFile


def _py(paths: list[str]) -> PythonIndex:
    return py_index(paths)


def test_python_absolute_and_submodule_imports() -> None:
    paths = ["app/__init__.py", "app/a.py", "app/pkg/__init__.py", "app/pkg/b.py", "app/pkg/c.py"]
    idx = _py(paths)
    text = "import app.a\nfrom app.pkg import b\nfrom app.pkg.c import thing\n"
    targets, ok = py_imports("main.py", text, idx)
    assert ok
    assert targets == ["app/a.py", "app/pkg/b.py", "app/pkg/c.py"]


def test_python_from_package_attribute_links_init() -> None:
    idx = _py(["app/__init__.py", "app/pkg/__init__.py", "app/pkg/b.py"])
    targets, _ = py_imports("main.py", "from app.pkg import helper\n", idx)
    assert targets == ["app/pkg/__init__.py"]


def test_python_relative_imports() -> None:
    paths = ["app/__init__.py", "app/x/__init__.py", "app/x/a.py", "app/x/b.py", "app/y.py"]
    idx = _py(paths)
    text = "from . import b\nfrom .b import f\nfrom .. import y\nfrom ..y import g\n"
    targets, ok = py_imports("app/x/a.py", text, idx)
    assert ok
    assert targets == ["app/x/b.py", "app/y.py"]


def test_python_src_root() -> None:
    idx = _py(["src/lib/__init__.py", "src/lib/core.py"])
    targets, _ = py_imports("scripts/run.py", "from lib.core import go\n", idx)
    assert targets == ["src/lib/core.py"]


def test_python_stdlib_excluded_and_external_packages() -> None:
    idx = _py(["app/a.py"])
    text = "import os, sys\nimport requests.adapters\nfrom yaml import safe_load\nimport json\n"
    targets, _ = py_imports("app/a.py", text, idx)
    assert targets == ["pkg:pypi:requests", "pkg:pypi:yaml"]


def test_python_syntax_error_is_counted_not_raised() -> None:
    idx = _py(["a.py"])
    assert py_imports("a.py", "def broken(:\n", idx) == ([], False)
    graph, stats = build_graph(
        [SourceFile(path="a.py", text="def broken(:\n"), SourceFile(path="b.py", text="import a\n")]
    )
    assert stats.parse_failures == 1
    assert stats.files_parsed == 1
    assert graph.has_edge("b.py", "a.py")


def test_js_specifier_extraction_and_comments() -> None:
    text = """
import a from './a';
import type { T } from "./types";
export * from './re';
export { x } from './x';
const y = require('./y');
const z = await import('./z');
import './side';
// import nope from './nope';
/* require('./nope2') */
const url = "http://example.test/not-a-comment";
"""
    specs = extract_specifiers(text)
    assert specs == ["./a", "./types", "./re", "./x", "./side", "./y", "./z"]
    assert "http://example.test" in strip_comments(text)


def test_js_relative_and_index_resolution() -> None:
    paths = ["src/a.ts", "src/b.tsx", "src/lib/index.ts", "src/util.js", "src/c.ts"]
    idx = js_index(paths)
    text = "import b from './b'; import l from './lib'; import u from './util.js'; import c from './c.js'"
    assert js_imports("src/a.ts", text, idx) == [
        "src/b.tsx",
        "src/c.ts",
        "src/lib/index.ts",
        "src/util.js",
    ]


def test_js_scoped_and_bare_packages() -> None:
    idx = js_index(["a.ts"])
    text = """
import x from '@scope/pkg/deep/file';
import y from 'lodash/fp';
import fs from 'node:fs';
import p from 'path';
import r from 'react';
"""
    assert js_imports("a.ts", text, idx) == [
        "pkg:npm:@scope/pkg",
        "pkg:npm:lodash",
        "pkg:npm:react",
    ]


def test_js_tsconfig_paths() -> None:
    tsconfig = """{
      // comment
      "compilerOptions": { "baseUrl": ".", "paths": { "@/*": ["src/*"], "~lib": ["src/lib/index.ts"] },
      }
    }"""
    paths = ["src/app.ts", "src/utils/format.ts", "src/lib/index.ts", "tsconfig.json"]
    idx = js_index([p for p in paths if p.endswith(".ts")], {"tsconfig.json": tsconfig})
    text = "import f from '@/utils/format'; import l from '~lib'; import m from '@/missing'"
    assert js_imports("src/app.ts", text, idx) == ["src/lib/index.ts", "src/utils/format.ts"]


def test_graph_truncation_and_package_nodes() -> None:
    files = [SourceFile(path=f"m{i}.py", text="import requests\n") for i in range(5)]
    graph, stats = build_graph(files, max_files=3)
    assert stats.truncated
    assert stats.files_parsed == 3
    assert graph.nodes["pkg:pypi:requests"]["kind"] == "package"
    assert stats.languages == {"python": 3}
