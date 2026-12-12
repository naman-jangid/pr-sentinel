import { Badge } from "@/components/ui/badge";
import { VERDICT_BAR } from "@/components/report/verdict-banner";
import { VERDICT_LABEL } from "@/lib/format";
import type { RiskAssessment } from "@/types/api";

export function ScoreSection({ assessment }: { assessment: RiskAssessment }) {
  return (
    <section aria-labelledby="score-h" className="space-y-3 rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-baseline gap-3">
        <h2 id="score-h" className="text-lg font-semibold">
          Risk score
        </h2>
        <span className="text-2xl font-semibold tabular-nums">{assessment.display_score} / 100</span>
        <Badge variant="outline">Band: {VERDICT_LABEL[assessment.band]}</Badge>
      </div>
      <ul className="space-y-2">
        {assessment.dimensions.map((d) => (
          <li
            key={d.key}
            className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 text-sm sm:grid-cols-[14rem_1fr_9rem]"
          >
            <span>
              {d.label}{" "}
              <span className="text-xs text-muted-foreground">
                (weight {Math.round(d.weight * 100)}%)
              </span>
            </span>
            {d.computed ? (
              <>
                <div
                  role="meter"
                  aria-label={`${d.label} score`}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Math.round(d.score)}
                  className="hidden h-2 overflow-hidden rounded-full bg-muted sm:block"
                >
                  <div
                    className={`h-full ${VERDICT_BAR[assessment.band]}`}
                    style={{ width: `${Math.min(100, Math.max(0, d.score))}%` }}
                  />
                </div>
                <span className="text-right font-mono text-xs tabular-nums text-muted-foreground">
                  {Math.round(d.score)} · contributes {d.contribution.toFixed(1)}
                </span>
              </>
            ) : (
              <span className="text-xs italic text-muted-foreground sm:col-span-2">
                Not analysed
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
