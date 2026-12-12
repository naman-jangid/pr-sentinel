from app.ingestion.diff import (
    build_diff_summary,
    parse_name_status_z,
    parse_numstat_z,
    parse_unified_diff,
    unquote_git_path,
)

PATCH = """diff --git a/app/settings.py b/app/settings.py
index 1111111..2222222 100644
--- a/app/settings.py
+++ b/app/settings.py
@@ -3,2 +3,6 @@ import os
 BUCKET = 1
-REGION = 2
+REGION = 3
+
+++not_a_header = True
+KEY = "x"
 END = 4
diff --git a/old.py b/old.py
deleted file mode 100644
--- a/old.py
+++ /dev/null
@@ -1,2 +0,0 @@
-a
-b
diff --git a/new.txt b/new.txt
new file mode 100644
--- /dev/null
+++ b/new.txt
@@ -0,0 +1 @@
+hello
\\ No newline at end of file
"""


def test_parse_unified_diff_line_numbers() -> None:
    hunks = parse_unified_diff(PATCH)
    settings = hunks["app/settings.py"][0]
    assert settings.added_lines == [4, 5, 6, 7]
    assert settings.removed_lines == [4]
    assert settings.header == "import os"
    assert hunks["old.py"][0].removed_lines == [1, 2]
    assert hunks["new.txt"][0].added_lines == [1]


def test_parse_name_status_and_numstat_with_rename_and_binary() -> None:
    ns = parse_name_status_z(b"M\0a.py\0R087\0old/x.py\0new/x.py\0A\0img.png\0D\0gone.py\0")
    assert [(e.status, e.path, e.previous_path) for e in ns] == [
        ("modified", "a.py", None),
        ("renamed", "new/x.py", "old/x.py"),
        ("added", "img.png", None),
        ("removed", "gone.py", None),
    ]
    # explicit \x00 separators: adjacent literals must not merge into octal escapes like "\02"
    num = parse_numstat_z(
        b"\x00".join([b"3\t1\ta.py", b"2\t2\t", b"old/x.py", b"new/x.py", b"-\t-\timg.png", b""])
    )
    assert num == {"a.py": (3, 1, False), "new/x.py": (2, 2, False), "img.png": (0, 0, True)}


def test_build_summary_classifies_files() -> None:
    ns = parse_name_status_z(
        b"M\0src/app.ts\0A\0tests/test_app.py\0M\0package-lock.json\0M\0requirements-dev.txt\0"
    )
    summary = build_diff_summary(ns, {}, "", patch_truncated=True)
    by_path = {f.path: f for f in summary.files}
    assert by_path["src/app.ts"].language == "typescript"
    assert by_path["tests/test_app.py"].is_test
    assert by_path["package-lock.json"].is_lockfile
    assert by_path["requirements-dev.txt"].is_manifest
    assert summary.diff_truncated and summary.limitations


def test_unquote_git_path() -> None:
    assert unquote_git_path('"a\\tb.py"') == "a\tb.py"
    assert unquote_git_path('"caf\\303\\251.py"') == "café.py"
    assert unquote_git_path("plain.py") == "plain.py"
