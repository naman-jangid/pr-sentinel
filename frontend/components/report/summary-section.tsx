import type { ReportSummary } from "@/types/api";

export function SummarySection({ summary }: { summary: ReportSummary }) {
  return (
    <section aria-labelledby="summary-h" className="space-y-3 rounded-xl border bg-card p-5">
      <h2 id="summary-h" className="text-lg font-semibold">
        Summary
      </h2>
      <p className="whitespace-pre-wrap text-sm">{summary.deterministic}</p>
      {summary.ai ? (
        <div className="space-y-1 rounded-lg border border-dashed p-3">
          <p className="text-xs font-medium text-muted-foreground">AI summary (validated)</p>
          <p className="whitespace-pre-wrap text-sm">{summary.ai}</p>
        </div>
      ) : null}
      {summary.recommended_actions.length > 0 ? (
        <div>
          <h3 className="mb-1 text-sm font-medium">Recommended actions</h3>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {summary.recommended_actions.map((a, i) => (
              <li key={i}>
                {a.text}
                {a.finding_ids.length > 0 ? (
                  <span className="text-xs text-muted-foreground"> ({a.finding_ids.join(", ")})</span>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
