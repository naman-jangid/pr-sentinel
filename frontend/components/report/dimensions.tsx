import { FindingLinks } from "@/components/report/finding-nav";
import type { DimensionScore, RiskAssessment } from "@/types/api";

function barColor(score: number): string {
  if (score >= 70) return "bg-orange-500";
  if (score >= 30) return "bg-amber-500";
  return "bg-slate-500";
}

function DimensionRow({ d }: { d: DimensionScore }) {
  return (
    <li className="space-y-1 py-2 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span>
          {d.label} <span className="text-xs text-muted-foreground">weight {Math.round(d.weight * 100)}%</span>
        </span>
        {d.computed ? (
          <span className="font-mono text-xs tabular-nums text-muted-foreground">
            {Math.round(d.score)}/100 &middot; +{d.contribution.toFixed(1)} pts
          </span>
        ) : (
          <span className="text-xs italic text-muted-foreground">Not analysed</span>
        )}
      </div>
      {d.computed ? (
        <div
          role="meter"
          aria-label={`${d.label} score`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(d.score)}
          className="h-1.5 overflow-hidden rounded-full bg-muted"
        >
          <div
            className={`h-full ${barColor(d.score)}`}
            style={{ width: `${Math.min(100, Math.max(0, d.score))}%` }}
          />
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">
          The inputs for this dimension did not run, so it adds nothing to the score.
        </p>
      )}
      {d.computed && d.driver_finding_ids.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
          drivers: <FindingLinks ids={d.driver_finding_ids} />
        </div>
      ) : null}
    </li>
  );
}

export function Dimensions({ assessment }: { assessment: RiskAssessment }) {
  return (
    <section aria-labelledby="dims-h" className="space-y-2 rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="dims-h" className="text-lg font-semibold">
          Risk dimensions
        </h2>
        <span className="font-mono text-sm tabular-nums">
          weighted score {assessment.score.toFixed(1)} &rarr; shown as {assessment.display_score}/100
        </span>
      </div>
      <p className="text-xs text-muted-foreground">
        Each dimension scores 0-100; its contribution is weight &times; score. The display score is
        rounded to the nearest 5 to avoid false precision.
      </p>
      <ul className="divide-y">
        {assessment.dimensions.map((d) => (
          <DimensionRow key={d.key} d={d} />
        ))}
      </ul>
    </section>
  );
}
