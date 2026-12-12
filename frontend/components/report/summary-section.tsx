import { FindingLinks } from "@/components/report/finding-nav";
import type { ReportSummary } from "@/types/api";

export function SummarySection({ summary }: { summary: ReportSummary }) {
  return (
    <section aria-labelledby="summary-h" className="space-y-3 rounded-xl border bg-card p-5">
      <h2 id="summary-h" className="text-lg font-semibold">
        Summary
      </h2>
      <p className="text-sm whitespace-pre-wrap">{summary.deterministic}</p>
      {summary.ai ? (
        <div className="space-y-1 rounded-lg border border-dashed border-violet-400 p-3">
          <p className="text-xs font-medium text-muted-foreground">
            AI summary (hypothesis; citations validated)
          </p>
          <p className="text-sm whitespace-pre-wrap">{summary.ai}</p>
        </div>
      ) : null}
      {summary.recommended_actions.length > 0 ? (
        <div>
          <h3 className="mb-1 text-sm font-medium">Recommended actions</h3>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {summary.recommended_actions.map((a, i) => (
              <li key={i}>
                {a.text} <FindingLinks ids={a.finding_ids} />
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
