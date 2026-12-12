"""The single LangGraph StateGraph (docs/architecture.md §5)."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from app.schemas.enums import AIStatus
from app.workflow.nodes import Nodes, WorkflowDeps
from app.workflow.state import AnalysisState
from app.workflow.tracking import StepRecorder, tracked

FATAL_NODES = frozenset({"ingest_pr", "prepare_workspace", "analyze_diff", "generate_report"})
SCANNER_LEAVES = [
    "run_semgrep",
    "run_gitleaks",
    "run_osv",
    "run_guarddog",
    "fetch_package_metadata",
    "calculate_blast_radius",
]
AI_NODES = ("contextual_llm_analysis", "validate_evidence")


def build_graph(deps: WorkflowDeps, recorder: StepRecorder) -> Any:
    nodes = Nodes(deps)
    graph = StateGraph(AnalysisState)
    for name in (
        "ingest_pr",
        "prepare_workspace",
        "analyze_diff",
        "run_semgrep",
        "run_gitleaks",
        "analyze_dependency_changes",
        "run_osv",
        "run_guarddog",
        "fetch_package_metadata",
        "build_import_graph",
        "calculate_blast_radius",
        "correlate_findings",
        "calculate_risk_score",
        *AI_NODES,
    ):
        node_fn: Any = tracked(name, getattr(nodes, name), recorder, fatal=name in FATAL_NODES)
        graph.add_node(name, node_fn)

    async def generate_report(state: AnalysisState) -> Any:
        if state.get("ai_status") == AIStatus.SKIPPED:
            reason = state.get("ai_skip_reason") or "skipped"
            for name in AI_NODES:
                await recorder.skip(name, f"Skipped: {reason.replace('_', ' ')}")
        return await tracked("generate_report", nodes.generate_report, recorder, fatal=True)(state)

    graph.add_node("generate_report", generate_report)

    graph.add_edge(START, "ingest_pr")
    graph.add_edge("ingest_pr", "prepare_workspace")
    graph.add_edge("prepare_workspace", "analyze_diff")
    for branch in (
        "run_semgrep",
        "run_gitleaks",
        "analyze_dependency_changes",
        "build_import_graph",
    ):
        graph.add_edge("analyze_diff", branch)
    for branch in ("run_osv", "run_guarddog", "fetch_package_metadata"):
        graph.add_edge("analyze_dependency_changes", branch)
    graph.add_edge("build_import_graph", "calculate_blast_radius")
    graph.add_edge(SCANNER_LEAVES, "correlate_findings")  # waits for every branch
    graph.add_edge("correlate_findings", "calculate_risk_score")

    def route_ai(state: AnalysisState) -> str:
        return "skip" if state.get("ai_status") == AIStatus.SKIPPED else "ai"

    graph.add_conditional_edges(
        "calculate_risk_score",
        route_ai,
        {"ai": "contextual_llm_analysis", "skip": "generate_report"},
    )
    graph.add_edge("contextual_llm_analysis", "validate_evidence")
    graph.add_edge("validate_evidence", "generate_report")
    graph.add_edge("generate_report", END)
    return graph.compile()
