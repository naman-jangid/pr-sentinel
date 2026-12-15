---
name: local-commits-only
description: "GitHub remote decided 2026-12-14 (naman-jangid/pr-sentinel, public); commit identity must be the personal noreply email, never the work email"
metadata:
  node_type: memory
  type: project
  originSessionId: bb182b3a-5189-4c37-a2f8-eed996296a0b
  modified: 2026-12-14T07:39:19.654Z
---

The user chose the remote on 2026-12-14: https://github.com/naman-jangid/pr-sentinel (public, owned by the user's personal account; pushes are made by the `naman-hl` gh login, which is a collaborator — the user accepted that). Pushing `main` there is now allowed when the user asks for it.

**Why:** the repo is shared with an external reviewer; the user did not want the work email in public history, so all commits were rewritten to `Naman Jangid <65181984+naman-jangid@users.noreply.github.com>` (repo-local git config is set to it; a local tag `backup/pre-author-rewrite` holds the old history and must never be pushed).

**How to apply:** before any push, check `git log --format='%ae'` shows only the noreply email, never push tags (`git push origin main` only), never force-push without asking; never squash or rewrite history. Keep the repo free of company and client references (master-prompt rule).
