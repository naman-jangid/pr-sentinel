"""Capped AI escalation (risk model section 11). Pure: no I/O.

AI may only raise the verdict, never above `policy.ai.max_escalation` (default REVIEW_REQUIRED),
never to BLOCK, and never changes the score, gates or floors.
"""

from __future__ import annotations

from app.risk_engine.policy import Policy
from app.schemas.ai import ValidatedInsight
from app.schemas.assessment import RiskAssessment, RuleTrigger
from app.schemas.enums import Verdict

_LEVEL = {"info": 0, "low": 1, "medium": 2, "high": 3}


def escalating_insights(insights: list[ValidatedInsight]) -> list[ValidatedInsight]:
    """Validated insights with severity_suggestion >= medium and confidence >= medium."""
    return [
        i
        for i in insights
        if i.status == "validated"
        and _LEVEL[i.severity_suggestion] >= _LEVEL["medium"]
        and _LEVEL[i.confidence] >= _LEVEL["medium"]
    ]


def apply_ai_escalation(
    assessment: RiskAssessment, insights: list[ValidatedInsight], policy: Policy
) -> RiskAssessment:
    base = assessment.model_copy(
        update={
            "ai_adjusted_verdict": None,
            "final_verdict": assessment.deterministic_verdict,
            "triggers": [t for t in assessment.triggers if t.kind != "ai_escalation"],
        }
    )
    drivers = escalating_insights(insights)
    cap = policy.ai.max_escalation
    if not drivers or cap == Verdict.BLOCK or assessment.deterministic_verdict.rank >= cap.rank:
        return base
    ids = [i.id for i in drivers]
    trigger = RuleTrigger(
        rule_id="ai.validated_concern",
        kind="ai_escalation",
        verdict=cap,
        explanation=(
            f"{len(ids)} AI hypothesis(es) with verified evidence ({', '.join(ids)}) raised the "
            f"verdict to {cap.value} (AI escalation cap). AI does not change the score."
        ),
    )
    return base.model_copy(
        update={
            "ai_adjusted_verdict": cap,
            "final_verdict": cap,
            "triggers": [*base.triggers, trigger],
        }
    )
