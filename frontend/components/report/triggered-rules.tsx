import { Badge } from "@/components/ui/badge";
import { VERDICT_LABEL } from "@/lib/format";
import type { RuleTrigger } from "@/types/api";

export function TriggeredRules({ triggers }: { triggers: RuleTrigger[] }) {
  return (
    <section aria-labelledby="rules-h" className="space-y-3 rounded-xl border bg-card p-5">
      <h2 id="rules-h" className="text-lg font-semibold">
        Triggered rules
      </h2>
      {triggers.length === 0 ? (
        <p className="text-sm text-muted-foreground">No gate, floor or coverage rules triggered.</p>
      ) : (
        <ul className="space-y-3">
          {triggers.map((t) => (
            <li key={`${t.rule_id}`} className="space-y-1 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="secondary">{t.kind}</Badge>
                <span className="font-mono text-xs">{t.rule_id}</span>
                <span className="text-muted-foreground">resulting verdict:</span>
                <span className="font-medium">{VERDICT_LABEL[t.verdict]}</span>
              </div>
              <p>{t.explanation}</p>
              {t.finding_ids.length > 0 ? (
                <p className="text-xs text-muted-foreground">Findings: {t.finding_ids.join(", ")}</p>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
