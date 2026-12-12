"""Supply-chain signals and package risk (docs/risk-model.md section 7.3). Pure."""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any

import yaml
from pydantic import BaseModel

from app.rules import RULES_DIR
from app.schemas.deps import BEHAVIOURAL_CATEGORIES, PackageMetadata, PackageSignal, SignalCategory

SIGNALS_PATH = RULES_DIR / "supply_chain_signals.yaml"
HEURISTIC_NOTE = "Heuristic signal: does not prove malicious behaviour."
_INSTALL_HOOKS = ("preinstall", "install", "postinstall", "prepare")
_NETWORK_OR_SHELL = re.compile(
    r"(curl|wget|https?://|node\s+-e|child_process|require\(['\"]https?['\"]\)|\bsh\s+-c|bash|"
    r"powershell|nc\s|python\s+-c|eval\()",
    re.IGNORECASE,
)


class SignalDef(BaseModel):
    category: SignalCategory
    weight: float
    label: str


class SignalRules(BaseModel):
    signals: dict[str, SignalDef]
    guarddog: dict[str, str]


@lru_cache
def load_signal_rules(text: str | None = None) -> SignalRules:
    raw = yaml.safe_load(text if text is not None else SIGNALS_PATH.read_text(encoding="utf-8"))
    rules = SignalRules.model_validate(raw)
    unknown = set(rules.guarddog.values()) - set(rules.signals)
    if unknown:
        raise ValueError(f"guarddog mapping references unknown signals: {sorted(unknown)}")
    return rules


def make_signal(
    rules: SignalRules,
    signal_id: str,
    source: str,
    evidence: str,
    *,
    file_path: str | None = None,
    simulated: bool = False,
) -> PackageSignal:
    definition = rules.signals[signal_id]
    return PackageSignal(
        signal_id=signal_id,
        category=definition.category,
        weight=definition.weight,
        source=source,
        evidence=evidence[:500],
        file_path=file_path,
        simulated=simulated,
    )


def metadata_signals(
    meta: PackageMetadata, now: datetime, rules: SignalRules
) -> list[PackageSignal]:
    """Signals derivable from registry metadata (npm scripts, ages, maintainers)."""
    if meta.status != "ok":
        return []
    simulated = meta.source == "fixture"
    out: list[PackageSignal] = []

    def add(signal_id: str, evidence: str) -> None:
        out.append(
            make_signal(rules, signal_id, "registry_metadata", evidence, simulated=simulated)
        )

    hooks = {k: v for k, v in meta.install_scripts.items() if k in _INSTALL_HOOKS}
    risky = {k: v for k, v in hooks.items() if _NETWORK_OR_SHELL.search(v)}
    if risky:
        name, script = next(iter(sorted(risky.items())))
        add("install_script_network", f'"{name}" script runs: {script[:200]}')
    elif hooks or meta.has_install_scripts:
        names = ", ".join(sorted(hooks)) or "install script"
        add("install_script", f"Package declares install-time scripts: {names}")
    if meta.first_published_at is not None:
        age = now - meta.first_published_at
        if age < timedelta(days=7):
            add("new_package_7d", f"First published {max(0, age.days)} day(s) before analysis")
        elif age < timedelta(days=30):
            add("new_package_30d", f"First published {age.days} days before analysis")
    if meta.version_published_at is not None:
        hours = (now - meta.version_published_at).total_seconds() / 3600
        if hours < 72:
            add("fresh_version_72h", f"This version was published {max(0, int(hours))} hour(s) ago")
    if meta.maintainers_changed:
        add("maintainers_changed", "The maintainer set differs from the previous version")
    if meta.maintainer_count == 1 and not meta.repository_url:
        add("single_maintainer_no_repo", "One maintainer and no source repository link")
    return out


def guarddog_signals(
    results: dict[str, Any], rules: SignalRules, *, simulated: bool = False
) -> list[PackageSignal]:
    """Map GuardDog JSON `results` (rule id -> matches) to signals."""
    out: list[PackageSignal] = []
    hits = {rule: value for rule, value in results.items() if value}

    def first_location(value: Any) -> tuple[str | None, str]:
        if isinstance(value, list) and value and isinstance(value[0], dict):
            loc = str(value[0].get("location") or "")
            match = " ".join(str(value[0].get("match") or "").split())[:120]
            return (loc.split(":", 1)[0] or None), f"{loc}: {match}" if match else loc
        return None, " ".join(str(value).split())[:200]

    for rule, value in sorted(hits.items()):
        signal_id = rules.guarddog.get(rule)
        if signal_id is None:
            continue
        path, where = first_location(value)
        out.append(
            make_signal(
                rules,
                signal_id,
                "guarddog",
                f"GuardDog rule {rule} matched at {where}",
                file_path=path,
                simulated=simulated,
            )
        )
    env = hits.get("threat-runtime-environment-read")
    net = hits.get("capability-network-outbound") or hits.get("capability-network-download")
    if env and net:
        path, env_where = first_location(env)
        _, net_where = first_location(net)
        out.append(
            make_signal(
                rules,
                "env_read_and_network_send",
                "guarddog",
                f"Environment read ({env_where}) together with outbound network ({net_where})",
                file_path=path,
                simulated=simulated,
            )
        )
    return out


def dedupe_signals(signals: list[PackageSignal]) -> list[PackageSignal]:
    """One signal per signal_id (highest weight wins, evidence from other sources appended)."""
    best: dict[str, PackageSignal] = {}
    for s in signals:
        current = best.get(s.signal_id)
        if current is None or s.weight > current.weight:
            best[s.signal_id] = s
        elif s.source != current.source and s.evidence not in current.evidence:
            best[s.signal_id] = current.model_copy(
                update={"evidence": f"{current.evidence} | {s.evidence}"[:800]}
            )
    # install_script_network supersedes the weaker presence-only signal.
    if "install_script_network" in best:
        best.pop("install_script", None)
    if "new_package_7d" in best:
        best.pop("new_package_30d", None)
    return list(best.values())


def package_risk(signals: list[PackageSignal]) -> float:
    """Risk model 7.3: noisy-OR with caps unless behaviour is corroborated across categories."""
    if not signals:
        return 0.0
    raw = 1.0 - math.prod(1.0 - s.weight for s in signals)
    categories = {s.category for s in signals}
    if len(categories) < 2:
        return min(raw, 0.30)
    if not categories & BEHAVIOURAL_CATEGORIES:
        return min(raw, 0.35)
    return raw
