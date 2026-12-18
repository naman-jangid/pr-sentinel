# PR Sentinel

**PR Sentinel helps you decide what to check before merging a pull request.**

## Why I built it

I built PR Sentinel to answer a question that takes time to check during code review. **What could break in files that this pull request didn’t touch?** A diff shows the edits, but it leaves the reviewer to find the code that depends on them.

Take the **Silent breaker** demo. A developer renames `Order.total` to `Order.total_amount`. The code that creates orders uses the new name, but billing, notifications and reporting still use the old one. The scanner-only baseline rates this change `LOW_RISK`. PR Sentinel follows the imports, shows the three affected files and flags the change as `HIGH_RISK`.

[Try it locally](#quick-start) · [See the report](#screenshots) · [Read the evaluation](docs/evaluation.md)

## Quick start

You need Docker Desktop with Compose v2 and `make`. You can try all four demos without a GitHub token or Gemini key.

```bash
make up
```

1. Open [localhost:3000](http://localhost:3000). Choose **Off** under **AI reasoning** for a first run without Gemini.
2. Click **Run demo** on **Silent breaker**, or paste a [public GitHub pull request](https://github.com/pallets/markupsafe/pull/538) and click **Analyze PR**.
3. Open **Why** to see which rule set the verdict. In **Blast radius**, look for other files that still use the old field. Check **Coverage** to see which checks ran.
4. Open a finding to review the evidence. The browser that started the analysis holds the token needed to record a decision.

To run all four demos from a terminal, use the command below. It needs **Python 3.14 or later** on your host. It waits for the backend to start and prints a link to each report. Start a fresh demo in the browser if you want to try the review controls.

```bash
make demo-all AI=never
```

## Demo scenarios

Each demo uses a synthetic pull request. The scanners run on the example files. The report identifies simulated data, such as package registry details.

| Demo | What to look for | Expected verdict |
|---|---|---|
| Silent breaker | Three modules still read `Order.total`. The rule for outdated references raises the verdict even with a score of 10/100. | `HIGH_RISK` |
| Suspicious new dependency (`trojan-horse`) | Billing imports a package with several warning signs, including network access during installation. GuardDog checks the synthetic package source. | `HIGH_RISK` |
| Clean refactor | The public interface stays the same and the author updates the tests. | `LOW_RISK` |
| Leaked cloud credentials (`leaked-secret`) | Gitleaks finds a synthetic AWS key. The report hides its value and the policy blocks the change. | `BLOCK` |

**`LOW_RISK` only means that the checks that ran found no significant risk.** Always check what the analysis covered.

## How it works

```mermaid
flowchart TB
    UI["Next.js UI"] -->|"PR URL or demo scenario"| API["FastAPI"]
    API --> DB[("PostgreSQL")]
    API --> WF

    subgraph WF["LangGraph workflow (in-process)"]
        direction TB
        ING["Ingest PR<br/>REST metadata + hardened git"] --> DIFF["Diff"]
        DIFF --> SG["Semgrep"]
        DIFF --> GL["Gitleaks"]
        DIFF --> DEP["Dependency diff"]
        DEP --> OSV["OSV-Scanner"]
        DEP --> GD["GuardDog"]
        DEP --> REG["Registry metadata"]
        DIFF --> GR["Import graph<br/>blast radius"]
        SG & GL & OSV & GD & REG & GR --> COR["Correlate"]
        COR --> SC["Deterministic score<br/>gates + floors"]
        SC -.->|"optional"| AI["Gemini"]
        AI -.-> VAL["Evidence validator<br/>escalate only, max REVIEW_REQUIRED"]
        SC --> REP["Report"]
        VAL -.-> REP
    end

    REP --> HUM["Human review<br/>re-scores stored findings"]
```

PR Sentinel compares the pull request with its base, runs the relevant scanners and follows imports to find files that may be affected. It then applies the same [policy rules](docs/risk-model.md) to every analysis under that policy version.

The score sets a starting verdict. A **floor** sets a minimum verdict when a specific risk appears. A **gate** can block a change regardless of the score. For example, a newly committed credential can trigger `BLOCK` even when the rest of the change looks routine.

Gemini is optional. PR Sentinel checks the evidence behind each AI suggestion. Under the default policy, a validated concern can raise `LOW_RISK` to `REVIEW_REQUIRED`. It can never lower a verdict, block a change or change the score. A reviewer can record a decision with a reason, and the engine recalculates the result from the stored findings.

## Screenshots

These reports come from the synthetic demos. Click any image to see the details.

| Start an analysis | Read the verdict |
|---|---|
| ![Choose a public PR or a demo and set the AI mode](docs/images/landing.png) | ![The suspicious dependency raises the verdict to High risk](docs/images/report-verdict.jpg) |
| **See which rules fired** | **Find code that may break** |
| ![Rules and scores for the suspicious dependency](docs/images/report-why.jpg) | ![Three files still use Order.total after the rename](docs/images/blast-radius.jpg) |

Open a finding to see its source, evidence and review status. The report distinguishes scanner results, rule-based warning signs, AI hypotheses and findings confirmed by a reviewer.

![A rule flags changes to payments code and lists the two affected files](docs/images/finding-detail.jpg)

## What the checks cover

| Check | What it tells you |
|---|---|
| Semgrep | Which changed files match the bundled community rules or custom code rules? |
| Gitleaks | Did any commit in this PR contain a possible secret? |
| OSV-Scanner | Which known advisories appeared when the lockfiles changed? |
| GuardDog and registry metadata | Do new or updated packages show behaviour worth investigating? |
| Import graph | Which Python, JavaScript or TypeScript files depend on the changed code? Did related tests change? |
| Repository rules | Did the PR change sensitive areas, CI workflows, infrastructure or scanner settings? |

## AI and local settings

The **AI reasoning** switch applies to new PRs and demos. **Auto** asks Gemini when the analysis finds something to investigate. **Always** requests Gemini for every analysis if the server allows it. **Off** requests a run without Gemini. The browser remembers the choice in local storage.

If the browser blocks storage, the switch can show **Off** while the request uses **Auto**. Use `make demo-all AI=never` or leave Gemini unconfigured when you need to guarantee that no request goes to Gemini.

`make up` creates `.env` if it is missing. These settings are optional.

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Set both to enable Gemini. The model receives selected context from public PRs or synthetic demos. If Gemini fails, the report shows the failure and keeps the rule-based verdict. |
| `GITHUB_TOKEN` | Raises the request limit for public GitHub data. Read-only access is enough. |
| `RATE_LIMIT_PER_HOUR` | Sets how many analyses each client IP can start per hour. The local default is 30. |

The [API docs](http://localhost:8000/api/docs) and PostgreSQL (`localhost:5433`) are available only on the local machine.

## Evaluation

In the [recorded evaluation](docs/evaluation.md), the scanner-only baseline flagged 9 of the 13 cases labelled as needing attention. PR Sentinel flagged all 13 without Gemini. It matched the exact expected verdict in 14 of 17 cases. In the other three, it asked for review where the label called for high risk.

The project uses 17 examples written for this evaluation. One includes a real version of lodash with published advisories. These results describe those examples only. Gemini completed 8 of 17 requests before hitting its quota, so the run gives limited evidence about AI performance.

## Development

For development outside Docker, install [uv](https://docs.astral.sh/uv/), Node 24 and pnpm.

```bash
make help            # all commands
make test            # backend + frontend tests (starts Postgres if needed; no network, scanners stubbed)
make test-scanners   # real scanner integration tests inside the backend container
make lint            # ruff, ruff format --check, mypy, eslint, tsc
make eval            # evaluation harness → eval-results/ + docs/evaluation.md
```

The backend lives in `backend/app/`, the UI in `frontend/` and the demo data in `fixtures/scenarios/`. See [AGENTS.md](AGENTS.md) for contributor guidelines.

## Documentation

| Document | Contents |
|---|---|
| [SPEC.md](SPEC.md) | Requirements, data model, API contracts, acceptance criteria, MVP boundaries |
| [docs/architecture.md](docs/architecture.md) | Components, LangGraph workflow, scanner integration, decision log |
| [docs/risk-model.md](docs/risk-model.md) | Dimensions, gates/floors, worked examples (reproduced by tests) |
| [docs/security-model.md](docs/security-model.md) | Threat model and controls |
| [docs/evaluation.md](docs/evaluation.md) | Method, caveats and measured results |
| [fixtures/README.md](fixtures/README.md) | Scenario format and labels |
| [DESIGN.md](DESIGN.md) | UI palette, meaning colours (verdicts, provenance), typography and shape rules. |
| [AI_USAGE.md](AI_USAGE.md) | How I used AI, what I corrected and how I checked the results. Includes [configuration](.claude/README.md) and [session excerpts](docs/ai/sessions/README.md). |

## Limitations (MVP)

- PR Sentinel supports public GitHub PRs and local demos. It checks dependencies from npm and PyPI.
- The import graph shows which files depend on each other. It cannot prove which functions run at runtime.
- The analysis checks whether related tests changed. It never runs the PR’s tests, builds the submitted code or installs its dependencies.
- There are no user accounts. Review access depends on the token saved in the browser.

## Security note

**Keep this deployment local.** Scanners run as restricted subprocesses in the backend container. They share the backend’s operating system user even though the runner limits resources and removes application secrets from their environment. Public hosting requires a [separate scanner sandbox](docs/security-model.md) without access to application secrets. Review the Semgrep Rules License before offering a hosted service.
