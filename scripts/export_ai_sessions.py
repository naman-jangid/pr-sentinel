#!/usr/bin/env python3
"""Export Claude Code session logs for this project to readable, redacted Markdown.

Usage: python3 scripts/export_ai_sessions.py <claude-project-log-dir> <out-dir> [--full]

Reads the raw JSONL that Claude Code keeps under ~/.claude/projects/<project>/ (the main
session plus its subagent logs). By default it writes the key-part excerpts listed in
EXCERPTS plus one file per subagent; --full writes the whole main session, one file per
UTC day. What is kept and what is cut:

- kept: every user prompt (including ones sent mid-turn), every assistant message and
  every tool call (name + input)
- shortened: tool inputs and tool results over a size limit (marked "[... N chars cut]")
- collapsed: context-compaction summaries (inside <details>; dropped from excerpts)
- omitted: model reasoning blocks and harness-injected <system-reminder> text
- redacted: values of secrets from .env, API-key/token shapes, e-mail addresses other than
  GitHub noreply ones, the local macOS username, and the developer's employer name
"""

from __future__ import annotations

import getpass
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

TOOL_INPUT_LIMIT = 1500
TOOL_RESULT_LIMIT = 1200
WRITE_BODY_LIMIT = 600

REPO = Path(__file__).resolve().parent.parent


def _secret_values() -> list[str]:
    env = REPO / ".env"
    values: list[str] = []
    if env.exists():
        for line in env.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() in {"GEMINI_API_KEY", "IP_HASH_SALT", "GITHUB_TOKEN"}:
                value = value.strip()
                if len(value) >= 8 and not value.startswith("#"):
                    values.append(value)
    return values


SECRETS = _secret_values()
PATTERNS = [
    (re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[0-9A-Za-z]{20,}"), "[REDACTED_TOKEN]"),
    (re.compile(r"\bgithub_pat_[0-9A-Za-z_]{20,}"), "[REDACTED_TOKEN]"),
    (re.compile(r"\bsk-[0-9A-Za-z_\-]{20,}"), "[REDACTED_TOKEN]"),
    (re.compile(r"IP_HASH_SALT=[^\s`'\"]+"), "IP_HASH_SALT=[REDACTED]"),
    (re.compile(r"GEMINI_API_KEY=[^\s`'\"]+"), "GEMINI_API_KEY=[REDACTED]"),
    (
        re.compile(
            r"[A-Za-z0-9._%+\-]+@(?!users\.noreply\.github\.com|anthropic\.com)[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
        ),
        "[redacted-email]",
    ),
    (re.compile(r"/Users/[A-Za-z0-9._\-]+"), "/Users/<user>"),
    (re.compile(r"-Users-[A-Za-z0-9._]+-Desktop"), "-Users-<user>-Desktop"),
]
LOCAL_USER = getpass.getuser()
# Words that identify the developer's employer or unrelated work projects (not this repo).
PRIVATE_WORDS = re.compile(r"habile\w*|revbits|partnerportal", re.IGNORECASE)


def redact(text: str) -> str:
    for value in SECRETS:
        text = text.replace(value, "[REDACTED]")
    for pattern, repl in PATTERNS:
        text = pattern.sub(repl, text)
    text = text.replace(LOCAL_USER, "<user>")
    return PRIVATE_WORDS.sub("[redacted]", text)


def cut(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]}\n[... {len(text) - limit} chars cut]"


def fence(text: str) -> str:
    ticks = "````" if "```" in text else "```"
    return f"{ticks}\n{text}\n{ticks}"


def details(summary: str, body: str) -> str:
    return f"<details><summary>{summary}</summary>\n\n{fence(redact(body))}\n\n</details>\n"


def heading(turn: int, ts: str, note: str = "") -> str:
    return f"\n---\n\n## Prompt {turn} — {ts[:16].replace('T', ' ')} UTC{note}\n"


def models_of(entries: list[dict]) -> str:
    found = {(e.get("message") or {}).get("model") for e in entries if e.get("type") == "assistant"}
    return ", ".join(sorted(m for m in found if m and m != "<synthetic>"))


COMMAND = re.compile(
    r"<command-name>/?([^<]+)</command-name>.*?<command-args>(.*?)</command-args>", re.DOTALL
)
SYSTEM_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)


def user_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"
        )
    return ""


def tool_input(name: str, data: dict) -> str:
    if name == "Write":
        body = str(data.get("content", ""))
        return f"file: {data.get('file_path')}\n{cut(body, WRITE_BODY_LIMIT)}"
    if name == "Edit":
        return (
            f"file: {data.get('file_path')}\n--- old\n{cut(str(data.get('old_string', '')), 400)}"
            f"\n+++ new\n{cut(str(data.get('new_string', '')), 400)}"
        )
    if name == "Bash":
        return cut(str(data.get("command", "")), TOOL_INPUT_LIMIT)
    return cut(json.dumps(data, indent=1, ensure_ascii=False), TOOL_INPUT_LIMIT)


def tool_result(content: object) -> str:
    if isinstance(content, list):
        parts = []
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text":
                parts.append(c.get("text", ""))
            elif isinstance(c, dict) and c.get("type") == "image":
                parts.append("[image]")
        content = "\n".join(parts)
    return cut(str(content or ""), TOOL_RESULT_LIMIT)


def render(entries: list[dict]) -> dict[str, list[str]]:
    """Return Markdown lines grouped by UTC day."""
    days: dict[str, list[str]] = defaultdict(list)
    turn = 0
    for e in entries:
        ts = e.get("timestamp") or ""
        day = ts[:10] or "undated"
        out = days[day]
        msg = e.get("message") or {}
        kind = e.get("type")
        if kind == "user":
            content = msg.get("content")
            if isinstance(content, list) and any(
                isinstance(c, dict) and c.get("type") == "tool_result" for c in content
            ):
                for c in content:
                    if isinstance(c, dict) and c.get("type") == "tool_result":
                        label = "Tool error" if c.get("is_error") else "Tool result"
                        out.append(details(label, tool_result(c.get("content"))))
                continue
            text = SYSTEM_REMINDER.sub("", user_text(content)).strip()
            if not text or e.get("isMeta"):
                continue
            if e.get("isCompactSummary") or text.startswith("This session is being continued"):
                out.append(details(f"Context compaction summary ({ts[:16]}Z)", cut(text, 20000)))
                continue
            command = COMMAND.search(text)
            if command:
                out.append(f"_Slash command: `/{command.group(1)} {command.group(2).strip()}`_\n")
                continue
            if text.startswith("<task-notification>"):
                out.append(details("Background task notification", cut(text, 800)))
                continue
            if text.startswith("<bash-input>"):
                cmd = text.removeprefix("<bash-input>").removesuffix("</bash-input>").strip()
                out.append(f"**Developer ran in the shell:**\n\n{fence(redact(cmd))}\n")
                continue
            if text.startswith("<bash-stdout>"):
                out.append(details("Shell output", cut(text, TOOL_RESULT_LIMIT)))
                continue
            if text.startswith("<local-command-stdout>"):
                body = text.removeprefix("<local-command-stdout>").removesuffix(
                    "</local-command-stdout>"
                )
                out.append(f"_Command output:_ {redact(cut(body, 600))}\n")
                continue
            turn += 1
            out.append(heading(turn, ts))
            out.append(redact(text) + "\n")
        elif kind == "attachment":
            att = e.get("attachment") or {}
            if (
                att.get("type") == "queued_command"
                and (att.get("origin") or {}).get("kind") == "human"
            ):
                turn += 1
                out.append(heading(turn, ts, " (sent while the assistant was working)"))
                out.append(redact(str(att.get("prompt", ""))) + "\n")
        elif kind == "assistant":
            for c in msg.get("content") or []:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "text" and c.get("text", "").strip():
                    out.append(f"**Assistant:**\n\n{redact(c['text'].strip())}\n")
                elif c.get("type") == "tool_use":
                    name = c.get("name", "?")
                    call = fence(redact(tool_input(name, c.get("input") or {})))
                    out.append(f"**Tool call — `{name}`**\n\n{call}\n")
    return days


def load(path: Path) -> list[dict]:
    entries = []
    for line in path.read_text().splitlines():
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


# Key parts of the build, cut from the main session verbatim. A bound is either a prompt
# number (the section starts at that prompt's heading) or the opening words of an
# assistant message. The end bound is exclusive; None means the end of that day.
EXCERPTS = [
    (
        "01-architecture-phase-0",
        "Architecture decision: Phase 0 design before any code",
        "2026-12-12",
        1,
        3,
    ),
    (
        "02-refactor-python-3-15",
        "Refactor: runtime upgrade to Python 3.15 (and an .env parsing bug)",
        "2026-12-12",
        8,
        None,
    ),
    (
        "03-bug-fixture-diff-loss",
        "Tricky bug: a fixture PR that showed 0 changed files",
        "2026-12-13",
        "First run of the new fixtures",
        "Yes, everything left on my side",
    ),
    (
        "04-bug-guarddog-crash",
        "Tricky bug: GuardDog crash hidden behind a rate limit",
        "2026-12-13",
        13,
        None,
    ),
    (
        "05-gemini-live-verification",
        "Live LLM verification and model choice",
        "2026-12-14",
        "The backend now has the key and model",
        20,
    ),
    (
        "06-review-of-second-assistant-code",
        "Code review: checking another AI assistant's edits",
        "2026-12-14",
        20,
        21,
    ),
]
COMPACTION = re.compile(r"<details><summary>Context compaction summary.*?</details>\n", re.DOTALL)


def _offset(text: str, bound: int | str | None, default: int) -> int:
    if bound is None:
        return default
    needle = (
        f"\n---\n\n## Prompt {bound} " if isinstance(bound, int) else f"**Assistant:**\n\n{bound}"
    )
    at = text.find(needle)
    if at < 0:
        raise SystemExit(f"excerpt bound not found: {bound!r}")
    return at


def write_excerpts(days: dict[str, list[str]], dst: Path, model: str) -> None:
    for slug, title, day, start, end in EXCERPTS:
        text = "\n".join(days[day])
        body = text[_offset(text, start, 0) : _offset(text, end, len(text))]
        body = COMPACTION.sub("", body)
        header = (
            f"# {title}\n\n"
            f"Excerpt from the main Claude Code session ({day}, model {model}), copied verbatim "
            "from the raw log by `scripts/export_ai_sessions.py`. Tool output is shortened and "
            "secrets are redacted; see the README in this folder.\n"
        )
        (dst / f"{slug}.md").write_text(header + body + "\n")


def write_subagent(sub: Path, dst: Path) -> None:
    meta_path = sub.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    entries = load(sub)
    desc = meta.get("description", sub.stem)
    slug = re.sub(r"[^a-z0-9]+", "-", desc.lower()).strip("-")
    body: list[str] = []
    for _, lines in sorted(render(entries).items()):
        body.extend(lines)
    header = (
        f"# Subagent: {desc}\n\n"
        f"Type: {meta.get('agentType', '?')} · model: {models_of(entries)} · "
        "launched by the main session in the background.\n"
        "The first prompt below is the brief the main session wrote for it.\n"
    )
    (dst / f"subagent-{slug}.md").write_text(header + "\n".join(body) + "\n")


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    full = "--full" in sys.argv[3:]
    dst.mkdir(parents=True, exist_ok=True)
    for log in sorted(src.glob("*.jsonl")):
        entries = load(log)
        days = render(entries)
        if full:
            for day, lines in sorted(days.items()):
                if day != "undated" and lines:
                    title = f"# Claude Code main session — {day}\n\n"
                    (dst / f"main-session-{day}.md").write_text(title + "\n".join(lines) + "\n")
        else:
            write_excerpts(days, dst, models_of(entries))
        for sub in sorted((log.with_suffix("") / "subagents").glob("*.jsonl")):
            write_subagent(sub, dst)


if __name__ == "__main__":
    main()
