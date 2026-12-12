import { FindingLink } from "@/components/report/finding-nav";
import { formatDateTime, humanize, VERDICT_LABEL } from "@/lib/format";
import { DECISION_LABEL } from "@/lib/review";
import type { ReviewView } from "@/types/api";

export function ReviewHistoryList({ reviews, compact = false }: { reviews: ReviewView[]; compact?: boolean }) {
  const sorted = [...reviews].sort((a, b) => b.created_at.localeCompare(a.created_at));
  return (
    <ol className="space-y-2">
      {sorted.map((r) => (
        <li key={r.review_id} className="space-y-1 rounded-md border p-2 text-sm">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-medium">{DECISION_LABEL[r.decision]}</span>
            {!compact ? (
              r.finding_id ? (
                <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                  on <FindingLink id={r.finding_id} />
                </span>
              ) : (
                <span className="text-xs text-muted-foreground">on the analysis verdict</span>
              )
            ) : null}
            <span className="text-xs text-muted-foreground">
              {humanize(r.original_classification) || "-"} &rarr;{" "}
              {r.new_verdict ? VERDICT_LABEL[r.new_verdict] : humanize(r.updated_classification)}
            </span>
            <span className="ml-auto font-mono text-xs text-muted-foreground">
              {formatDateTime(r.created_at)}
              {r.reviewer_label ? ` · ${r.reviewer_label}` : ""}
            </span>
          </div>
          <p className="text-sm whitespace-pre-wrap">{r.reason}</p>
        </li>
      ))}
    </ol>
  );
}

export function ReviewHistory({ reviews }: { reviews: ReviewView[] }) {
  return (
    <section aria-labelledby="reviews-h" className="space-y-3 rounded-xl border bg-card p-5">
      <h2 id="reviews-h" className="text-lg font-semibold">
        Review history ({reviews.length})
      </h2>
      {reviews.length === 0 ? (
        <p className="text-sm text-muted-foreground">No human decisions recorded yet.</p>
      ) : (
        <ReviewHistoryList reviews={reviews} />
      )}
    </section>
  );
}
