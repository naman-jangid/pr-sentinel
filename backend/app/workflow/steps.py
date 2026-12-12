"""Workflow steps in display order (drives `analysis_steps` and the progress UI)."""

from __future__ import annotations

STEPS: list[tuple[str, str]] = [
    ("ingest_pr", "Fetch pull request"),
    ("prepare_workspace", "Prepare isolated workspace"),
    ("analyze_diff", "Analyse diff"),
    ("run_semgrep", "Semgrep (SAST)"),
    ("run_gitleaks", "Gitleaks (secrets)"),
    ("analyze_dependency_changes", "Dependency changes"),
    ("run_osv", "OSV-Scanner (known vulnerabilities)"),
    ("run_guarddog", "GuardDog (package behaviour)"),
    ("fetch_package_metadata", "Package registry metadata"),
    ("build_import_graph", "Import graph"),
    ("calculate_blast_radius", "Blast radius"),
    ("correlate_findings", "Correlate findings"),
    ("calculate_risk_score", "Risk scoring"),
    ("contextual_llm_analysis", "AI contextual reasoning"),
    ("validate_evidence", "Evidence validation"),
    ("generate_report", "Generate report"),
]
STEP_LABELS = dict(STEPS)
STEP_ORDER = {name: i for i, (name, _label) in enumerate(STEPS)}
