# PR Sentinel — Security Model

**Run this version locally.** The backend and scanners share a container and operating system user. The runner limits what each scanner receives and how many resources it can use. Before public hosting, scanners need a separate environment with no access to application secrets.

A pull request can contain misleading instructions, unexpected files or sensitive values. This document explains how PR Sentinel handles those inputs and where risks remain.

## 1. Assets

| Asset | Why it matters |
|---|---|
| Application secrets (`GEMINI_API_KEY`, `GITHUB_TOKEN`, DB credentials, `IP_HASH_SALT`) | Abuse, cost, data access |
| Database contents (analyses, review decisions) | Integrity of risk decisions |
| Host / container resources | Availability (CPU, memory, disk, GitHub rate limit, LLM quota) |
| Report integrity | Reviewers act on it; a PR must not be able to make itself look safe |
| Secrets found in scanned repositories | Must not be re-exposed by PR Sentinel |

## 2. Trust boundaries and adversaries

```
[User browser] ──untrusted input──▶ [backend API] ──▶ [workflow]
                                           │              ├── untrusted: GitHub metadata, git content, diffs
                                           │              ├── untrusted: package registries, package archives
                                           │              ├── untrusted: scanner output (derived from untrusted input)
                                           │              └── untrusted: LLM output
                                           ▼
                                        [Postgres]
```

Adversaries:
1. **Malicious PR author.** Wants to hide risk (suppress scanners, inject prompts, poison evidence) or attack PR Sentinel itself (path traversal, symlinks, git hooks, parser bombs).
2. **Abusive API user.** Wants SSRF, resource exhaustion, quota burn, or tampering with others' reviews.
3. **Malicious package publisher.** Package archives and metadata analysed by GuardDog and registry fetchers.
4. **Prompt injector.** Text in code, comments, PR body or package metadata aimed at the LLM.

## 3. Input validation: PR URL

- Grammar (anchored, after trimming whitespace):
  `^https://github\.com/(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/(?P<repo>[A-Za-z0-9._-]{1,100})/pull/(?P<number>[1-9][0-9]{0,6})(?:/(?:files|commits|checks))?/?$`
- Query strings and fragments are rejected. Repo names `.` and `..` are rejected. The input is normalised to the canonical PR URL.
- **SSRF-safe by construction:** the user's URL is never fetched. Outbound URLs are built from `(owner, repo, number)` against fixed hosts.
- Requests use one shared `httpx` client with:
  - a host allowlist (`api.github.com`, `github.com`, `registry.npmjs.org`, `pypi.org`, `api.osv.dev`, `generativelanguage.googleapis.com`)
  - HTTPS only and manual redirect handling with re-validation against the allowlist
  - connect/read timeouts and a response size cap (default 5 MB)

Other inputs (review reasons, reviewer labels) are length-limited by Pydantic and stored as text. Enumerated fields are enums.

## 4. Never execute untrusted code

- PR code is never run, built, imported or tested. Dependencies are never installed.
- GuardDog downloads and **statically** analyses package archives, which is the tool's design. There is no `npm install` and no `pip install`.
- The fixture "suspicious" package in Scenario A is synthetic, non-functional, never installed, and uses reserved `.invalid` domains. It exists only to trigger static heuristics.

## 5. Workspace and git hardening

| Threat | Control |
|---|---|
| Git hooks executing on checkout | `-c core.hooksPath=/dev/null`; the clone never runs repo-provided hooks |
| Symlink escape (`repo/link → /etc/passwd`, `~/.ssh`) | `-c core.symlinks=false` (symlinks become plain text files). All file reads resolve `realpath` and must stay inside the workspace |
| Submodules pulling other repos / protocols | `--no-recurse-submodules`; `-c protocol.allow=never -c protocol.https.allow=always` |
| LFS smudge filters / huge blobs | `GIT_LFS_SKIP_SMUDGE=1`; repo size checked via REST before cloning (`MAX_REPO_SIZE_MB`, default 300); per-file read cap 1 MB |
| Interactive prompts / credential helpers | `GIT_TERMINAL_PROMPT=0`, `-c credential.helper=` (empty), `GIT_CONFIG_NOSYSTEM=1`, `HOME=<tmp>` |
| Path traversal via filenames | Paths from `git diff -z` are treated as opaque repo-relative strings; joins are validated; no extraction of archives except by GuardDog inside its temp dir |
| Disk exhaustion | Partial clone (`--filter=blob:none`), timeouts, cleanup in `finally`, startup janitor |
| Cross-analysis leakage | One directory per analysis id, created with mode 0700, deleted after the run |

## 6. Scanner execution (MVP: decision D3)

- Scanners run as subprocesses of the non-root backend. They use `create_subprocess_exec` with an argv list (**never a shell**) and a **scrubbed environment** that contains no application variables.
- Each run has a wall-clock timeout with process-group kill, plus `RLIMIT_CPU`, `RLIMIT_FSIZE` and `RLIMIT_NPROC`. The container has memory/CPU/PID limits (`mem_limit`, `cpus`, `pids_limit`), `cap_drop: [ALL]` and `security_opt: [no-new-privileges:true]`.
- Repository-controlled scanner configuration is removed before scanning, and changes to it are reported (`scanner_tampering`). PR Sentinel passes its own config explicitly (`--config`, `--disable-nosem`, `--gitleaks-ignore-path`).
- Semgrep metrics are disabled. Rule packs are vendored at image build, so no rule download happens at runtime.
- Scanner output is parsed as untrusted JSON: size-capped, schema-validated with Pydantic, unknown fields ignored.

**Residual risk (accepted for the local MVP, documented in the README):** a scanner vulnerability triggered by crafted repository content could execute code as the backend's UID inside the backend container, and could therefore read that process's environment (Gemini key, DB URL). Mitigations in the MVP:
- Pinned, checksummed scanner versions
- No shell
- Resource limits
- The container holds only low-value secrets (a free-tier key, a local DB)

**Required before any hosted/public deployment:** move scanners into a separate secret-free sandbox container (the original design), then add egress allowlisting.

## 7. LLM safety

| Threat | Control |
|---|---|
| Prompt injection in code/PR body/metadata | Content is wrapped in `<untrusted_repository_content>` blocks. The system prompt declares it data-only. Delimiter strings occurring inside content are escaped. A deterministic heuristic flags injection-like phrases in the diff as an `intent_mismatch`/`heuristic` signal ("Diff contains text addressed to AI reviewers") |
| Injection causing harmful actions | The model has **no tools** and no side effects. It returns schema-constrained JSON only |
| Injection making a PR look safe | AI cannot downgrade, suppress or BLOCK (decision D6). Deterministic findings are always shown |
| Hallucinated evidence | `llm/validator.py` rejects citations whose finding id, file, lines, quote, package or vulnerability id do not exist in the analysis state and the exact excerpts sent |
| Data exposure to the LLM provider | Only public-repository content in the MVP. Secrets found by Gitleaks are redacted from excerpts before sending. Free-tier Gemini terms may allow Google to use submitted content; never send private code without explicit authorisation and a paid/approved data-handling tier |
| Cost/quota abuse | ≤ 1 call (+1 schema retry) per analysis; token budget; AI skipped when the per-hour quota is exceeded (`ai_status=skipped`, reason `quota`) |

## 8. API and abuse controls

- **Rate limiting:** per-IP (salted SHA-256 hash, never the raw IP) analysis creation quota, checked with a DB count over the last hour (`RATE_LIMIT_PER_HOUR`, default 10). Global concurrency is `MAX_CONCURRENT_ANALYSES` with a bounded in-memory queue, returning `503 queue_full` beyond it.
- **Limits:**
  - changed files ≤ 300 (`MAX_CHANGED_FILES`)
  - diff ≤ 2 MB
  - graph ≤ 5,000 files
  - analysis wall-clock ≤ 10 min
  - request body ≤ 16 KB
- **Reviews:** require the per-analysis review token. It is 32 random bytes, returned once, and stored as SHA-256. Comparison is constant-time.
- **Analysis ids:** UUIDv4 (unguessable). Listing endpoints are disabled outside `APP_ENV=local`.
- **CORS:** none needed; the frontend proxies same-origin. If enabled later, use an explicit origin allowlist.
- **Headers:** standard security headers on the frontend (CSP without `unsafe-inline` scripts where feasible, `X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors 'none'`).

## 9. Output safety (XSS and secret re-exposure)

- The frontend renders all repository-, scanner- and LLM-derived text as plain text. There is no `dangerouslySetInnerHTML` and no HTML-enabled markdown. Links from package metadata are shown as text, not anchors.
- Gitleaks runs with `--redact`. The normaliser additionally masks any secret-like value in snippets (keeps ≤ 4 leading characters), and stored evidence snippets are ≤ 20 lines.
- Logs pass through a redaction processor. Workspace contents are never logged.

## 10. Secrets and configuration

- All secrets come from environment variables, with `.env` for local use only. `.env` is git-ignored, and `.env.example` contains placeholders only.
- Secrets are never written to the DB, reports or logs. Startup logs which optional integrations are configured, not their values.
- CI uses GitHub Actions secrets only where needed. There are no LLM calls in CI: tests use a stub provider and recorded fixtures.

## 11. Supply chain of PR Sentinel itself

- Lockfiles committed (`uv.lock`, `pnpm-lock.yaml`). Scanner binaries pinned with SHA-256 verification in the Dockerfile.
- Base images pinned by tag (digest pinning in Phase 9).
- Gitleaks runs on PR Sentinel's own repository in CI.
- Every new dependency is justified in the PR that adds it (AGENTS.md).

## 12. Security test checklist (automated where feasible)

- [ ] URL validator: valid, invalid, edge cases (unicode, `@`, ports, `..`, query, other hosts, `http://`).
- [ ] Outbound client refuses non-allowlisted hosts and redirects to them.
- [ ] Workspace: a fixture repo with a symlink to `/etc/passwd` yields no outside reads; a repo-supplied hook never runs.
- [ ] Repo `.semgrepignore`/`nosemgrep`/`.gitleaksignore` does not suppress findings, and does produce `scanner_tampering`.
- [ ] Scanner subprocess env contains none of the app's variables (test asserts env keys).
- [ ] Prompt-injection fixture: the injected instruction does not change the verdict; a fabricated citation is rejected.
- [ ] Review endpoint rejects a missing or wrong token.
- [ ] No raw secret value in DB rows or logs after scanning the secret fixture.
