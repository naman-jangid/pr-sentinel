"""Policy model and loader (docs/risk-model.md §13)."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

from app.rules import RULES_DIR
from app.schemas.enums import AIMode, Verdict

DEFAULT_POLICY_PATH = RULES_DIR / "policy.yaml"


class Weights(BaseModel):
    vulnerability_severity: float = Field(ge=0, le=1)
    exploitability: float = Field(ge=0, le=1)
    dependency_reputation: float = Field(ge=0, le=1)
    code_change: float = Field(ge=0, le=1)
    secret_exposure: float = Field(ge=0, le=1)
    cicd_config: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _sum_to_one(self) -> Weights:
        total = sum(self.model_dump().values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"weights must sum to 1.0 (got {total:.4f})")
        return self


class Bands(BaseModel):
    review_required: float = Field(gt=0, lt=100)
    high_risk: float = Field(gt=0, le=100)

    @model_validator(mode="after")
    def _ordered(self) -> Bands:
        if self.review_required >= self.high_risk:
            raise ValueError("bands.review_required must be below bands.high_risk")
        return self


class Factors(BaseModel):
    preexisting: float = Field(ge=0, le=1)
    test_path_secret: float = Field(ge=0, le=1)


class BlastRadiusPolicy(BaseModel):
    max_depth: int = Field(ge=1, le=10)
    stale_dependents_high_risk: int = Field(ge=1)


class Gates(BaseModel):
    secret_introduced: bool = True
    known_malicious: bool = True
    critical_reachable: bool = True


class Floors(BaseModel):
    high_finding: bool = True
    secret_low_confidence: bool = True
    supply_chain_corroborated: Verdict | None = Verdict.HIGH_RISK
    supply_chain_suspicious: Verdict | None = Verdict.REVIEW_REQUIRED
    stale_dependents: bool = True
    sensitive_untested: bool = True
    scanner_tampering: bool = True
    ci_dangerous_trigger: bool = True


class AIPolicy(BaseModel):
    mode: AIMode = AIMode.AUTO
    max_escalation: Verdict = Verdict.REVIEW_REQUIRED

    @model_validator(mode="after")
    def _cap(self) -> AIPolicy:
        if self.max_escalation == Verdict.BLOCK:
            raise ValueError("AI may never escalate to BLOCK")
        return self


class Policy(BaseModel):
    name: str
    weights: Weights
    bands: Bands
    factors: Factors
    blast_radius: BlastRadiusPolicy
    gates: Gates
    floors: Floors
    ai: AIPolicy

    def content_hash(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return "sha256:" + hashlib.sha256(canonical.encode()).hexdigest()


def load_policy(path: Path = DEFAULT_POLICY_PATH) -> Policy:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Policy.model_validate(data)


@lru_cache
def get_active_policy() -> Policy:
    return load_policy()
