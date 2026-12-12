"""Repository intelligence models: import graph, blast radius, tests, sensitive paths (SPEC 6.3)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SymbolKind = Literal["function", "class", "method", "field", "variable", "export"]
SymbolChange = Literal["removed", "signature_changed", "added"]


class SourceFile(BaseModel):
    """A file's text as loaded by the workflow (the analysis/ modules never read the disk)."""

    path: str  # repo-relative, POSIX separators
    text: str


class SensitiveCategory(BaseModel):
    name: str
    weight: float
    dimension: Literal["code_change", "cicd_config"] = "code_change"
    paths: list[str]  # glob patterns, "**" spans directories


class SensitiveFile(BaseModel):
    path: str
    categories: list[str]
    weight: float  # max category weight


class Dependent(BaseModel):
    path: str
    depth: int  # 1 = imports a changed file directly
    via_path: list[str]  # shortest chain: [dependent, ..., changed_file]
    is_test: bool = False
    sensitive_categories: list[str] = Field(default_factory=list)


class ChangedSymbol(BaseModel):
    file_path: str
    name: str  # "Order.total" for class members
    kind: SymbolKind
    change: SymbolChange
    before: str | None = None  # signature text at base
    after: str | None = None  # signature text at head


class StaleDependent(BaseModel):
    path: str
    imports_from: str  # the changed file it imports
    symbols: list[str]  # changed/removed symbol names it still references
    lines: list[int]  # 1-based lines where they are referenced
    is_test: bool = False
    sensitive_categories: list[str] = Field(default_factory=list)


class RelatedTest(BaseModel):
    path: str
    for_file: str  # the changed source file it covers
    reason: Literal["imports", "naming"]
    updated: bool  # changed in this PR


class GraphStats(BaseModel):
    files_parsed: int = 0
    parse_failures: int = 0
    truncated: bool = False
    edges: int = 0
    languages: dict[str, int] = Field(default_factory=dict)


class BlastRadius(BaseModel):
    changed_nodes: list[str] = Field(default_factory=list)  # changed source files in the graph
    dependents: list[Dependent] = Field(default_factory=list)
    changed_symbols: list[ChangedSymbol] = Field(default_factory=list)
    stale_dependents: list[StaleDependent] = Field(default_factory=list)
    related_tests: list[RelatedTest] = Field(default_factory=list)
    untested_changes: list[str] = Field(
        default_factory=list
    )  # changed source, no related test updated
    sensitive_files: list[SensitiveFile] = Field(default_factory=list)  # changed files only
    package_importers: dict[str, list[str]] = Field(default_factory=dict)  # "npm:name" → importers
    graph_stats: GraphStats = Field(default_factory=GraphStats)
    notes: list[str] = Field(default_factory=list)
