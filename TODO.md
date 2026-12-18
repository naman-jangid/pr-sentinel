# PR Sentinel roadmap

## Before public hosting

- [ ] Run scanners in a separate container without application secrets. The [security model](docs/security-model.md) describes why the current deployment is limited to local use.
- [ ] Restrict outbound network access from scanners to the services they need.
- [ ] Review proxy trust settings and rate limits for a hosted deployment.

## Planned improvements

- [ ] Add a durable queue so work can resume after a service restart.
- [ ] Allow maintainers to edit and version policies in the UI.
- [ ] Reuse completed analyses when the inputs and policy match.
- [ ] Improve JavaScript and TypeScript import analysis with Tree-sitter.
- [ ] Add a GitHub App for webhooks, PR comments and status checks.
- [ ] Evaluate Trivy as an additional scanner.

## Completed work

| Area | Result |
|---|---|
| PR analysis | Public GitHub PRs and four local examples use the same workflow. |
| Risk assessment | Four scanners, dependency changes and import analysis feed the [risk model](docs/risk-model.md). |
| AI reasoning | The model is optional. The engine checks cited evidence and limits how far a suggestion can raise a verdict. |
| Human review | Reviewers can record decisions and reasons. The engine recalculates the result using the original policy. |
| Evaluation | The [evaluation report](docs/evaluation.md) compares 17 labelled examples with a scanner-only baseline. |
| Interface | The [design guide](DESIGN.md) defines the theme and verdict colours. The [README](README.md#screenshots) shows the main screens. |
| Reliability | The AI switch keeps its value when browser storage is blocked. The CLI handles startup delays, waits longer than the backend timeout and supports Python 3.12. |

The [implementation plan](docs/implementation-plan.md) records the original milestones and acceptance criteria.
