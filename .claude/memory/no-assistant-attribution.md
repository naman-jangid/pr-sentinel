---
name: no-assistant-attribution
description: "AI attribution policy for pr-sentinel — keep Co-Authored-By trailers, AI_USAGE.md and the AI config/session files accurate; never rewrite history"
metadata:
  node_type: memory
  type: feedback
  originSessionId: bb182b3a-5189-4c37-a2f8-eed996296a0b
  modified: 2026-12-15T12:45:00.793Z
---

Keep an honest, complete record of AI use in pr-sentinel: `Co-Authored-By` trailers on AI-assisted commits, and CLAUDE.md, AGENTS.md, `.claude/`, `docs/ai/sessions/` and AI_USAGE.md tracked and current. Never rewrite or squash history.

**Why:** The repository is a reviewed deliverable, and how AI was used is part of what gets assessed. History was force-pushed once without the trailers (2026-12-14) and had to be restored (2026-12-15).

**How to apply:** When the workflow, tools or models change, update AI_USAGE.md. Re-run `python3 scripts/export_ai_sessions.py ~/.claude/projects/<project> docs/ai/sessions` only if a new key part should be added to `EXCERPTS`. Present the developer as the tech lead who directs and reviews the agents (accurate: they set the brief, decide policy, review output). Cursor appears only as facts in AI_USAGE.md, with no folder or transcript. See [[local-commits-only]].
