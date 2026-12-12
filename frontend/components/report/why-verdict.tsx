import { SeverityBadge } from "@/components/report/badges";
import { FindingLinks } from "@/components/report/finding-nav";
import { Badge } from "@/components/ui/badge";
import { VERDICT_LABEL, VERDICT_RANK } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { RiskAssessment, RiskGroup, RuleTrigger } from "@/types/api";

const KIND_BADGE: Record<RuleTrigger["kind"], { label: string; className: string }> = {
  gate: { label: "Gate", className: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-100" },
  floor: {
    label: "Floor",
    className: "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-100",
  },
  coverage: { label: "Coverage", className: "bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-100" },
  ai_escalation: {
    label: "AI escalation",
    className: "border border-dashed border-violet-400 bg-transparent text-violet-900 dark:text-violet-200",
  },
};

function TriggerItem({ t, deciding }: { t: RuleTrigger; deciding: boolean }) {
  const kind = KIND_BADGE[t.kind];
  return (
    <li className={cn("space-y-1 rounded-lg border p-3 text-sm", deciding && "border-foreground/30 bg-muted/40")}>
      <div className="flex flex-wrap items-center gap-2">
        <Badge className={kind.className}>{kind.label}</Badge>
        <span className="font-mono text-xs">{t.rule_id}</span>
        <span className="text-muted-foreground">&rarr;</span>
        <span className="font-medium">{VERDICT_LABEL[t.verdict]}</span>
        {deciding ? <Badge variant="outline">Sets the verdict</Badge> : null}
      </div>
      <p>{t.explanation}</p>
      {t.finding_ids.length > 0 ? (
        <p className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
          Findings: <FindingLinks ids={t.finding_ids} />
        </p>
      ) : null}
    </li>
  );
}

function GroupItem({ g }: { g: RiskGroup }) {
  return (
    <li className="space-y-1 rounded-lg border p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs font-semibold">{g.id}</span>
        <SeverityBadge severity={g.severity} />
        <span className="font-medium">{g.title}</span>
      </div>
      <p className="text-muted-foreground">{g.explanation}</p>
      <p className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
        Correlated findings: <FindingLinks ids={g.finding_ids} />
        <span className="font-mono">({g.rule_id})</span>
      </p>
    </li>
  );
}

export function WhyVerdict({
  assessment,
  riskGroups,
}: {
  assessment: RiskAssessment;
  riskGroups: RiskGroup[];
}) {
  const triggers = [...assessment.triggers].sort(
    (a, b) => VERDICT_RANK[b.verdict] - VERDICT_RANK[a.verdict],
  );
  const isDeciding = (t: RuleTrigger) =>
    t.kind === "ai_escalation"
      ? assessment.ai_adjusted_verdict === t.verdict
      : t.verdict === assessment.deterministic_verdict;
  return (
    <section aria-labelledby="why-h" className="space-y-4 rounded-xl border bg-card p-5">
      <h2 id="why-h" className="text-lg font-semibold">
        Why this verdict
      </h2>
      <div className="space-y-2">
        <h3 className="text-sm font-medium">Triggered rules</h3>
        {triggers.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No gate, floor or coverage rule fired. The verdict follows the score band.
          </p>
        ) : (
          <ul className="space-y-2">
            {triggers.map((t) => (
              <TriggerItem key={`${t.kind}:${t.rule_id}`} t={t} deciding={isDeciding(t)} />
            ))}
          </ul>
        )}
      </div>
      {riskGroups.length > 0 ? (
        <div className="space-y-2">
          <h3 className="text-sm font-medium">Correlated risks</h3>
          <p className="text-xs text-muted-foreground">
            Findings that together form one risk. Groups only combine existing findings; they never
            add new ones.
          </p>
          <ul className="space-y-2">
            {riskGroups.map((g) => (
              <GroupItem key={g.id} g={g} />
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
