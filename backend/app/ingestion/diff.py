"""Pure parsers for `git diff` output (name-status -z, numstat -z, unified patch)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ingestion.classify import (
    detect_language,
    is_generated_path,
    is_lockfile_path,
    is_manifest_path,
    is_test_path,
)
from app.schemas.pr import ChangedFile, DiffSummary, FileStatus, Hunk

_STATUS_MAP: dict[str, FileStatus] = {
    "A": "added",
    "M": "modified",
    "D": "removed",
    "R": "renamed",
    "C": "copied",
    "T": "type_changed",
}
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


@dataclass(frozen=True)
class NameStatus:
    status: FileStatus
    path: str
    previous_path: str | None


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="surrogateescape")


def parse_name_status_z(output: bytes) -> list[NameStatus]:
    tokens = [t for t in output.split(b"\0")]
    if tokens and tokens[-1] == b"":
        tokens.pop()
    entries: list[NameStatus] = []
    i = 0
    while i < len(tokens):
        code = _decode(tokens[i])
        letter = code[:1]
        if letter not in _STATUS_MAP:
            raise ValueError(f"unexpected name-status code: {code!r}")
        if letter in ("R", "C"):
            old, new = _decode(tokens[i + 1]), _decode(tokens[i + 2])
            entries.append(NameStatus(_STATUS_MAP[letter], new, old))
            i += 3
        else:
            entries.append(NameStatus(_STATUS_MAP[letter], _decode(tokens[i + 1]), None))
            i += 2
    return entries


def parse_numstat_z(output: bytes) -> dict[str, tuple[int, int, bool]]:
    """Map new path → (additions, deletions, is_binary)."""
    tokens = output.split(b"\0")
    result: dict[str, tuple[int, int, bool]] = {}
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if not token:
            i += 1
            continue
        adds, dels, path = [*_decode(token).split("\t", 2), "", ""][:3]
        binary = adds == "-" or dels == "-"
        a = 0 if binary else int(adds)
        d = 0 if binary else int(dels)
        if path == "":  # rename/copy: "adds\tdels\t\0old\0new\0"
            path = _decode(tokens[i + 2])
            i += 3
        else:
            i += 1
        result[path] = (a, d, binary)
    return result


def unquote_git_path(value: str) -> str:
    """Undo git's C-style quoting of unusual paths ("a\\tb", octal escapes)."""
    if not (len(value) >= 2 and value.startswith('"') and value.endswith('"')):
        return value
    out = bytearray()
    body = value[1:-1]
    i = 0
    simple = {"n": 10, "t": 9, '"': 34, "\\": 92, "a": 7, "b": 8, "f": 12, "r": 13, "v": 11}
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt in simple:
                out.append(simple[nxt])
                i += 2
                continue
            if nxt.isdigit() and i + 3 < len(body) + 1:
                out.append(int(body[i + 1 : i + 4], 8))
                i += 4
                continue
        out.extend(ch.encode("utf-8"))
        i += 1
    return out.decode("utf-8", errors="surrogateescape")


def _strip_prefix(path: str, prefix: str) -> str | None:
    path = unquote_git_path(path.split("\t", 1)[0])
    if path == "/dev/null":
        return None
    return path[len(prefix) :] if path.startswith(prefix) else path


def parse_unified_diff(text: str) -> dict[str, list[Hunk]]:
    """Parse a `git diff` patch into hunks keyed by new path (old path for deletions)."""
    hunks: dict[str, list[Hunk]] = {}
    old_path: str | None = None
    current_path: str | None = None
    hunk: Hunk | None = None
    old_left = new_left = 0
    old_no = new_no = 0

    for line in text.splitlines():
        if hunk is not None and (old_left > 0 or new_left > 0):
            tag = line[:1]
            if tag == "+":
                hunk.added_lines.append(new_no)
                new_no += 1
                new_left -= 1
                continue
            if tag == "-":
                hunk.removed_lines.append(old_no)
                old_no += 1
                old_left -= 1
                continue
            if tag == " " or line == "":
                old_no += 1
                new_no += 1
                old_left -= 1
                new_left -= 1
                continue
            if tag == "\\":  # "\ No newline at end of file"
                continue
            hunk = None  # malformed / truncated: fall through to header parsing
        if line.startswith("diff --git "):
            old_path = current_path = None
            hunk = None
        elif line.startswith("--- "):
            old_path = _strip_prefix(line[4:], "a/")
        elif line.startswith("+++ "):
            new_path = _strip_prefix(line[4:], "b/")
            current_path = new_path or old_path
            if current_path is not None:
                hunks.setdefault(current_path, [])
        elif line.startswith("@@") and current_path is not None:
            match = _HUNK_RE.match(line)
            if match is None:
                continue
            o_start, o_len, n_start, n_len, header = match.groups()
            hunk = Hunk(
                old_start=int(o_start),
                old_lines=int(o_len) if o_len is not None else 1,
                new_start=int(n_start),
                new_lines=int(n_len) if n_len is not None else 1,
                header=header.strip()[:200],
            )
            hunks[current_path].append(hunk)
            old_left, new_left = hunk.old_lines, hunk.new_lines
            old_no, new_no = hunk.old_start, hunk.new_start
    return hunks


def build_diff_summary(
    name_status: list[NameStatus],
    numstat: dict[str, tuple[int, int, bool]],
    patch_text: str,
    patch_truncated: bool,
) -> DiffSummary:
    files: list[ChangedFile] = []
    for entry in name_status:
        adds, dels, binary = numstat.get(entry.path, (0, 0, False))
        files.append(
            ChangedFile(
                path=entry.path,
                previous_path=entry.previous_path,
                status=entry.status,
                additions=adds,
                deletions=dels,
                is_binary=binary,
                language=detect_language(entry.path),
                is_test=is_test_path(entry.path),
                is_generated=is_generated_path(entry.path),
                is_manifest=is_manifest_path(entry.path),
                is_lockfile=is_lockfile_path(entry.path),
            )
        )
    limitations: list[str] = []
    if patch_truncated:
        limitations.append(
            "The diff exceeded the size limit; line-level analysis covers only the first part."
        )
    return DiffSummary(
        files=files,
        hunks=parse_unified_diff(patch_text),
        total_additions=sum(f.additions for f in files),
        total_deletions=sum(f.deletions for f in files),
        diff_truncated=patch_truncated,
        limitations=limitations,
    )
