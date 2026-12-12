"use client";

import { ArrowRight, Gavel } from "lucide-react";
import { useState } from "react";
import { OverrideVerdictForm } from "@/components/report/review-forms";
import { Button } from "@/components/ui/button";
import { LOW_RISK_COPY, VERDICT_LABEL, VERDICT_RANK } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { HumanOverrideView, RiskAssessment, RuleTrigger, Verdict, VerdictView } from "@/types/api";

export const VERDICT_STYLE: Record<Verdict, string> = {
  BLOCK: "border-red-300 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-100",
  HIGH_RISK:
    "border-orange-300 bg-orange-50 text-orange-900 dark:border-orange-900 dark:bg-orange-950 dark:text-orange-100",
  REVIEW_REQUIRED:
    "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100",
  LOW_RISK:
    "border-slate-300 bg-slate-50 text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100",
};

export const VERDICT_BAR: Record<Verdict, string> = {
  BLOCK: "bg-red-600",
  HIGH_RISK: "bg-orange-500",
  REVIEW_REQUIRED: "bg-amber-500",
  LOW_RISK: "bg-slate-500",
};

const KIND_LABEL: Record<RuleTrigger["kind"], string> = {
  gate: "gate",
  floor: "floor",
  coverage: "coverage rule",
  ai_escalation: "AI escalation",
};
const KIND_ORDER: Record<RuleTrigger["kind"], number> = {
  gate: 0,
  floor: 1,
  coverage: 2,
  ai_escalation: 3,
};

/** The deterministic triggers that set the deterministic verdict (highest kind first). */
export function decidingTriggers(assessment: RiskAssessment): RuleTrigger[] {
  return assessment.triggers
    .filter((t) => t.kind !== "ai_escalation" && t.verdict === assessment.deterministic_verdict)
    .sort((a, b) => KIND_ORDER[a.kind] - KIND_ORDER[b.kind]);
}

/** One sentence that says how score, band and rules produced the deterministic verdict. */
export function scoreExplanation(assessment: RiskAssessment): string {
  const scorePart = `Score ${assessment.display_score}/100 (band ${VERDICT_LABEL[assessment.band]})`;
  const det = assessment.deterministic_verdict;
  if (VERDICT_RANK[det] > VERDICT_RANK[assessment.band]) {
    const [first, ...rest] = decidingTriggers(assessment);
    if (first) {
      const more = rest.length > 0 ? ` (and ${rest.length} more rule${rest.length > 1 ? "s" : ""})` : "";
      return `${scorePart}: verdict raised to ${VERDICT_LABEL[det]} by ${KIND_LABEL[first.kind]} ${first.rule_id}${more}.`;
    }
    return `${scorePart}: verdict raised to ${VERDICT_LABEL[det]} by policy rules.`;
  }
  return `${scorePart}: the verdict follows the score band; no gate or floor raised it.`;
}

function TrailStep({
  label,
  verdict,
  note,
  active,
}: {
  label: string;
  verdict: Verdict | null;
  note?: string;
  active: boolean;
}) {
  return (
    <li
      className={cn(
        "min-w-0 rounded-lg border border-current/20 px-3 py-2",
        active ? "bg-background/70 font-medium" : "opacity-80",
      )}
    >
      <span className="block text-[11px] uppercase tracking-wide opacity-80">{label}</span>
      <span className="block text-sm">{verdict ? VERDICT_LABEL[verdict] : "No change"}</span>
      {note ? <span className="block text-xs font-normal break-words opacity-90">{note}</span> : null}
    </li>
  );
}

export function VerdictHeader({
  verdict,
  assessment,
  humanOverride,
  analysisId,
  reviewToken,
}: {
  verdict: VerdictView;
  assessment: RiskAssessment;
  humanOverride: HumanOverrideView | null;
  analysisId: string;
  reviewToken: string | null;
}) {
  const [overrideOpen, setOverrideOpen] = useState(false);
  const overridden = verdict.human_override !== null;
  const aiChanged = verdict.ai_adjusted !== null && verdict.ai_adjusted !== verdict.deterministic;
  const showTrail = overridden || aiChanged || verdict.final !== verdict.deterministic;
  const source = overridden
    ? "Set by human override"
    : aiChanged
      ? "Escalated by validated AI reasoning (capped by policy)"
      : "Decided by the deterministic risk engine";

  return (
    <section
      aria-label="Verdict"
      data-verdict={verdict.final}
      className={cn("space-y-4 rounded-xl border p-5", VERDICT_STYLE[verdict.final])}
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide opacity-80">Final verdict</p>
          <p className="text-3xl font-semibold tracking-tight">{VERDICT_LABEL[verdict.final]}</p>
          <p className="text-sm opacity-90">{source}</p>
          {verdict.final === "LOW_RISK" ? (
            <p className="text-sm font-medium">
              {LOW_RISK_COPY}. It is not a guarantee; check coverage and limitations below.
            </p>
          ) : null}
        </div>
        {reviewToken ? (
          <Button
            variant="outline"
            onClick={() => setOverrideOpen((o) => !o)}
            aria-expanded={overrideOpen}
          >
            <Gavel aria-hidden />
            Override verdict
          </Button>
        ) : null}
      </div>

      <div className="space-y-1 text-sm">
        <p>{scoreExplanation(assessment)}</p>
        <p className="text-xs opacity-80">
          Gates and floors decide the verdict. The weighted score only sets a minimum band, so a
          low score can still mean a high-risk verdict.
        </p>
      </div>

      {showTrail ? (
        <ol aria-label="Verdict trail" className="flex flex-wrap items-stretch gap-2">
          <TrailStep
            label="Deterministic"
            verdict={verdict.deterministic}
            active={!aiChanged && !overridden}
          />
          <ArrowRight aria-hidden className="size-4 self-center opacity-60" />
          <TrailStep
            label="AI-adjusted"
            verdict={aiChanged ? verdict.ai_adjusted : null}
            active={aiChanged && !overridden}
          />
          <ArrowRight aria-hidden className="size-4 self-center opacity-60" />
          <TrailStep
            label="Human override"
            verdict={verdict.human_override}
            note={humanOverride ? `Reason: ${humanOverride.reason}` : undefined}
            active={overridden}
          />
        </ol>
      ) : null}

      {reviewToken && overrideOpen ? (
        <OverrideVerdictForm
          analysisId={analysisId}
          token={reviewToken}
          onDone={() => setOverrideOpen(false)}
        />
      ) : null}
    </section>
  );
}
