"""Correlation (risk model sections 5-7): repository and dependency intelligence become
findings with evidence; reachability is attached; related findings form risk groups. Pure."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable
from pathlib import PurePosixPath

from app.analysis.sensitive_paths import classify_path
from app.analysis.supply_chain import HEURISTIC_NOTE, load_signal_rules
from app.ingestion.classify import is_test_path
from app.schemas.assessment import RiskGroup
from app.schemas.deps import DependencyChange
from app.schemas.enums import Category, Confidence, Introduced, Provenance, ScannerName, Severity
from app.schemas.findings import EvidenceRef, Finding
from app.schemas.repo import BlastRadius, SensitiveCategory

# Categories where an untested change raises floor F4. Migrations joined on 2026-12-14: a schema
# change (e.g. dropping a column) is irreversible in production and rarely covered by tests.
SENSITIVE_UNTESTED_CATEGORIES = frozenset(
    {"authentication", "authorization", "payments", "migrations"}
)
API_OR_MIGRATION = frozenset({"api_contracts", "migrations"})
REACH_TEST = 0.15
REACH_UNUSED = 0.25
REACH_TRANSITIVE = 0.4
REACH_PRODUCTION = 0.6
REACH_SENSITIVE = 1.0
_SEVERITY_ORDER = [Severity.INFO, Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]


def _fp(*parts: object) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:32]


def _severity_for(weight: float) -> Severity:
    return Severity.HIGH if weight >= 0.6 else Severity.MEDIUM if weight >= 0.3 else Severity.LOW


def _code_categories(categories: list[SensitiveCategory]) -> dict[str, SensitiveCategory]:
    return {c.name: c for c in categories if c.dimension == "code_change"}


def _sensitive_paths(br: BlastRadius, categories: list[SensitiveCategory]) -> dict[str, list[str]]:
    code = _code_categories(categories)
    out: dict[str, list[str]] = {}
    for sf in br.sensitive_files:
        names = [c for c in sf.categories if c in code]
        if names:
            out[sf.path] = names
    return out


# --- repository intelligence -> findings --------------------------------------------------


def repo_findings(br: BlastRadius, categories: list[SensitiveCategory]) -> list[Finding]:
    code = _code_categories(categories)
    sensitive = _sensitive_paths(br, categories)
    out: list[Finding] = []

    by_category: dict[str, list[str]] = defaultdict(list)
    for path, names in sensitive.items():
        for name in names:
            by_category[name].append(path)
    for name, paths in sorted(by_category.items()):
        weight = code[name].weight
        label = name.replace("_", " ")
        out.append(
            Finding(
                fingerprint=_fp("sensitive", name, *sorted(paths)),
                provenance=Provenance.HEURISTIC,
                sources=[ScannerName.SENTINEL_RULES],
                rule_id=f"sensitive.{name}",
                category=Category.SENSITIVE_CHANGE,
                severity=_severity_for(weight),
                confidence=Confidence.HIGH,
                title=f"Sensitive area changed: {label}",
                description=(
                    f"This PR changes {len(paths)} file(s) classified as {label} by server-side "
                    "path rules. Changes here deserve review by an owner of that area."
                ),
                file_path=sorted(paths)[0],
                introduced=Introduced.INTRODUCED,
                evidence=[
                    EvidenceRef(
                        kind="sensitive_path",
                        source=ScannerName.SENTINEL_RULES,
                        file_path=p,
                        detail=f"{p} matches the {label} path rules.",
                    )
                    for p in sorted(paths)
                ],
                signal_weight=weight,
            )
        )
        if name in API_OR_MIGRATION:
            out.append(
                Finding(
                    fingerprint=_fp("api_or_migration", name, *sorted(paths)),
                    provenance=Provenance.HEURISTIC,
                    sources=[ScannerName.SENTINEL_RULES],
                    rule_id=f"change.{name}",
                    category=Category.API_CONTRACT,
                    severity=Severity.MEDIUM,
                    confidence=Confidence.HIGH,
                    title=f"{'Migration' if name == 'migrations' else 'API contract'} changed",
                    description=(
                        "Schema migrations and API contracts affect other services and data; "
                        "check compatibility and rollout order."
                    ),
                    file_path=sorted(paths)[0],
                    introduced=Introduced.INTRODUCED,
                    evidence=[
                        EvidenceRef(
                            kind="sensitive_path",
                            source=ScannerName.SENTINEL_RULES,
                            file_path=p,
                            detail=f"{p} changed.",
                        )
                        for p in sorted(paths)
                    ],
                    signal_weight=0.40,
                )
            )

    stale_by_file: dict[str, list[int]] = defaultdict(list)
    for i, sd in enumerate(br.stale_dependents):
        stale_by_file[sd.imports_from].append(i)
    symbols_by_file: dict[str, list[str]] = defaultdict(list)
    for sym in br.changed_symbols:
        if sym.change != "added":
            symbols_by_file[sym.file_path].append(f"{sym.name} ({sym.change.replace('_', ' ')})")
    for changed_file, indexes in sorted(stale_by_file.items()):
        dependents = [br.stale_dependents[i] for i in indexes]
        count = len({d.path for d in dependents})
        weight = min(0.8, 0.4 + 0.1 * count)
        sensitive_count = sum(1 for d in dependents if d.sensitive_categories)
        symbols = sorted({s for d in dependents for s in d.symbols})
        out.append(
            Finding(
                fingerprint=_fp("stale", changed_file, *symbols),
                provenance=Provenance.HEURISTIC,
                sources=[ScannerName.SENTINEL_RULES],
                rule_id="interface.stale_dependents",
                category=Category.INTERFACE_CHANGE,
                severity=_severity_for(weight),
                confidence=Confidence.MEDIUM,  # name-based symbol matching
                title=f"{count} module(s) still use changed interface {', '.join(symbols)}",
                description=(
                    f"{changed_file} changes "
                    + ", ".join(symbols_by_file.get(changed_file, symbols))
                    + ", "
                    f"but {count} importing module(s) not updated in this PR still reference it"
                    + (
                        f", {sensitive_count} of them in a sensitive area"
                        if sensitive_count
                        else ""
                    )
                    + ". This is likely to fail at runtime. Matching is by name, so a reviewer "
                    "should confirm each reference."
                ),
                file_path=changed_file,
                introduced=Introduced.INTRODUCED,
                evidence=[
                    EvidenceRef(
                        kind="stale_dependent",
                        source=ScannerName.SENTINEL_RULES,
                        file_path=d.path,
                        line_start=d.lines[0] if d.lines else None,
                        line_end=d.lines[-1] if d.lines else None,
                        detail=(
                            f"{d.path} imports {d.imports_from} and references "
                            f"{', '.join(d.symbols)} on line(s) {', '.join(map(str, d.lines))}"
                            + (
                                f" [{', '.join(d.sensitive_categories)}]"
                                if d.sensitive_categories
                                else ""
                            )
                            + "; it is not changed in this PR."
                        ),
                    )
                    for d in dependents
                ],
                remediation="Update every remaining reference, or keep a compatibility alias.",
                signal_weight=weight,
            )
        )

    if br.untested_changes:
        sensitive_untested = [
            p
            for p in br.untested_changes
            if set(sensitive.get(p, [])) & SENSITIVE_UNTESTED_CATEGORIES
        ]
        weight = 0.40 if any(p in sensitive for p in br.untested_changes) else 0.25
        tests_by_file: dict[str, list[str]] = defaultdict(list)
        for t in br.related_tests:
            if not t.updated:
                tests_by_file[t.for_file].append(t.path)
        out.append(
            Finding(
                fingerprint=_fp("test_gap", *sorted(br.untested_changes)),
                provenance=Provenance.HEURISTIC,
                sources=[ScannerName.SENTINEL_RULES],
                rule_id="test_gap.untested_sensitive"
                if sensitive_untested
                else "test_gap.untested_changes",
                category=Category.TEST_GAP,
                severity=Severity.MEDIUM if weight > 0.3 else Severity.LOW,
                confidence=Confidence.MEDIUM,
                title=(
                    f"No related tests updated for {len(br.untested_changes)} changed file(s)"
                    + (" in a sensitive area" if sensitive_untested else "")
                ),
                description=(
                    "Source files changed without any related test (by import or naming "
                    "convention) changing in this PR. Tests were not executed by PR Sentinel."
                ),
                file_path=sorted(br.untested_changes)[0],
                introduced=Introduced.INTRODUCED,
                evidence=[
                    EvidenceRef(
                        kind="test_mapping",
                        source=ScannerName.SENTINEL_RULES,
                        file_path=p,
                        detail=(
                            f"{p}: related tests not updated: "
                            + ", ".join(sorted(set(tests_by_file[p])))
                            if tests_by_file.get(p)
                            else f"{p}: no related test found"
                        )
                        + (f" [{', '.join(sensitive[p])}]" if p in sensitive else ""),
                    )
                    for p in sorted(br.untested_changes)
                ],
                remediation="Add or update tests that cover the changed behaviour.",
                signal_weight=weight,
            )
        )
    return out


# --- dependency intelligence -> findings --------------------------------------------------


def supply_chain_findings(changes: list[DependencyChange]) -> list[Finding]:
    rules = load_signal_rules()
    out: list[Finding] = []
    for change in changes:
        for s in change.signals:
            source = {
                "guarddog": ScannerName.GUARDDOG,
                "registry_metadata": ScannerName.REGISTRY_METADATA,
            }.get(s.source, ScannerName.SENTINEL_RULES)
            label = rules.signals[s.signal_id].label
            out.append(
                Finding(
                    fingerprint=_fp("signal", change.ecosystem, change.name, s.signal_id),
                    provenance=Provenance.HEURISTIC,
                    sources=[source],
                    rule_id=s.signal_id,
                    category=Category.SUPPLY_CHAIN_SIGNAL,
                    severity=_severity_for(s.weight),
                    confidence=Confidence.MEDIUM,
                    title=f"{label}: {change.name}",
                    description=(
                        f"Signal on {change.ecosystem} package {change.name}"
                        f"{'@' + change.new_version if change.new_version else ''} "
                        f"({change.change_type} by this PR). {HEURISTIC_NOTE}"
                        + (" Signal from SIMULATED fixture data." if s.simulated else "")
                    ),
                    file_path=change.manifest_path or change.lockfile_path,
                    package_name=change.name,
                    package_ecosystem=change.ecosystem,
                    package_version=change.new_version,
                    introduced=Introduced.INTRODUCED,
                    evidence=[
                        EvidenceRef(
                            kind="package_signal",
                            source=source,
                            file_path=s.file_path,
                            detail=s.evidence,
                        )
                    ],
                    remediation=(
                        "Review the package source and publisher before merging; prefer a "
                        "well-established alternative."
                    ),
                    signal_weight=s.weight,
                )
            )
    return out


# --- reachability -------------------------------------------------------------------------


def _path_reach(path: str | None, sensitive: dict[str, list[str]]) -> float:
    if path is None:
        return REACH_PRODUCTION
    if is_test_path(path):
        return REACH_TEST
    return REACH_SENSITIVE if path in sensitive else REACH_PRODUCTION


def package_reach(
    change: DependencyChange | None,
    importers: Iterable[str],
    categories: list[SensitiveCategory],
    sensitive_lookup: dict[str, list[str]],
) -> float:
    code = set(_code_categories(categories))

    def is_sensitive(path: str) -> bool:
        sf = classify_path(path, categories)
        return path in sensitive_lookup or bool(sf and set(sf.categories) & code)

    importers = list(importers)
    production = [p for p in importers if not is_test_path(p)]
    if any(is_sensitive(p) for p in production):
        return REACH_SENSITIVE
    if production:
        return REACH_PRODUCTION
    if importers or (change is not None and change.is_dev):
        return REACH_TEST
    if change is not None and not change.is_direct:
        return REACH_TRANSITIVE
    return REACH_UNUSED


def attach_reach(
    findings: list[Finding],
    br: BlastRadius | None,
    changes: list[DependencyChange],
    categories: list[SensitiveCategory],
) -> list[Finding]:
    """Set `reach` on SAST, dependency-vulnerability and supply-chain findings."""
    if br is None:
        return findings
    sensitive = _sensitive_paths(br, categories)
    by_pkg = {(c.ecosystem, c.name): c for c in changes}
    out = []
    for f in findings:
        reach: float | None = None
        if f.category == Category.SAST:
            reach = _path_reach(f.file_path, sensitive)
        elif (
            f.package_name
            and f.package_ecosystem
            and f.category in (Category.DEPENDENCY_VULNERABILITY, Category.SUPPLY_CHAIN_SIGNAL)
        ):
            key = f"{f.package_ecosystem}:{_import_name(f.package_ecosystem, f.package_name)}"
            reach = package_reach(
                by_pkg.get((f.package_ecosystem, f.package_name)),
                br.package_importers.get(key, []),
                categories,
                sensitive,
            )
        out.append(f.model_copy(update={"reach": reach}) if reach is not None else f)
    return out


def _import_name(ecosystem: str, name: str) -> str:
    # PyPI distribution names are normalised; import names usually use underscores.
    return name.replace("-", "_").lower() if ecosystem == "pypi" else name


def importers_for(br: BlastRadius, change: DependencyChange) -> list[str]:
    key = f"{change.ecosystem}:{_import_name(change.ecosystem, change.name)}"
    return br.package_importers.get(key, [])


# --- risk groups --------------------------------------------------------------------------


def _max_severity(findings: list[Finding]) -> str:
    return max((f.severity for f in findings), key=_SEVERITY_ORDER.index).value


def risk_groups(findings: list[Finding], br: BlastRadius | None) -> list[RiskGroup]:
    groups: list[RiskGroup] = []

    def add(rule_id: str, title: str, explanation: str, members: list[Finding]) -> None:
        if members:
            groups.append(
                RiskGroup(
                    id=f"RG{len(groups) + 1}",
                    rule_id=rule_id,
                    title=title,
                    explanation=explanation,
                    finding_ids=[f.display_id for f in members],
                    severity=_max_severity(members),
                )
            )

    by_package: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    for f in findings:
        if f.package_name and f.package_ecosystem:
            by_package[(f.package_ecosystem, f.package_name)].append(f)
    for (eco, name), members in sorted(by_package.items()):
        signals = [f for f in members if f.category == Category.SUPPLY_CHAIN_SIGNAL]
        vulns = [f for f in members if f.category == Category.DEPENDENCY_VULNERABILITY]
        reach = max((f.reach or 0.0 for f in members), default=0.0)
        if signals and reach >= REACH_PRODUCTION:
            add(
                "dep.suspicious_and_used",
                f"Suspicious package {name} is used by production code",
                f"{len(signals)} supply-chain signal(s) on {eco} package {name}, which is imported "
                "by production code (import-level reachability).",
                signals,
            )
        elif signals:
            add(
                "dep.suspicious",
                f"Supply-chain signals on {name}",
                f"{len(signals)} supply-chain signal(s) on {eco} package {name}.",
                signals,
            )
        if vulns and reach >= REACH_PRODUCTION:
            add(
                "dep.vuln_reachable",
                f"Vulnerable {name} is imported by production code",
                "Reachability is import-level, not call-graph: the vulnerable function may still "
                "be unreachable.",
                vulns,
            )
        elif vulns:
            add(
                "dep.vuln_unused",
                f"Vulnerable {name} is not imported by analysed code",
                "Not imported by analysed code (it may be transitive or loaded dynamically).",
                vulns,
            )

    stale = [f for f in findings if f.rule_id == "interface.stale_dependents"]
    gaps = [f for f in findings if f.category == Category.TEST_GAP]
    if stale:
        add(
            "interface.stale_dependents",
            "Changed interface with stale dependents",
            "Callers that were not updated still use the old interface"
            + (" and related tests were not updated." if gaps else "."),
            stale + gaps,
        )
    sensitive = [f for f in findings if f.category == Category.SENSITIVE_CHANGE]
    if sensitive and gaps:
        add(
            "sensitive.untested",
            "Sensitive code changed without test changes",
            "Sensitive areas changed and no related test changed in this PR.",
            sensitive + gaps,
        )
    for f in findings:
        if (
            f.category == Category.SECRET
            and f.file_path
            and (
                f.file_path.startswith(".github/")
                or PurePosixPath(f.file_path).suffix
                in (".yml", ".yaml", ".toml", ".ini", ".env", ".json", ".cfg")
            )
        ):
            add(
                "secret.in_ci_or_config",
                "Secret in CI or configuration file",
                "Configuration and CI files are widely readable and copied; exposure is broader.",
                [f],
            )
    tampering = [f for f in findings if f.category == Category.SCANNER_TAMPERING]
    if tampering:
        nearby = [
            f
            for f in findings
            if f.provenance == Provenance.SCANNER
            and any(f.file_path == t.file_path for t in tampering)
        ]
        add(
            "scanner.tampering",
            "Security scanner suppression",
            "The PR changes scanner configuration or adds suppressions"
            + (", near scanner findings." if nearby else "."),
            tampering + nearby,
        )
    _ = br
    return groups
