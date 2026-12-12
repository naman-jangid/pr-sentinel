"use client";

import { Bot } from "lucide-react";
import { useState } from "react";
import { FindingLink } from "@/components/report/finding-nav";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatLocation, humanize, VERDICT_LABEL } from "@/lib/format";
import type { AIEvidence, AIResult, AIView, ValidatedInsight } from "@/types/api";

const DETERMINISTIC = "The verdict is fully deterministic.";

const SKIP_TEXT: Record<string, string> = {
  not_configured: "AI reasoning is off: no Gemini API key configured.",
  disabled_by_request: "AI reasoning was turned off for this analysis.",
  low_signal: "AI reasoning was skipped: this PR had too little signal to justify it (auto mode).",
  not_implemented: "AI reasoning is not available in this build yet.",
};

/** Honest one-line status for every AI state that is not a successful run. */
export function aiStatusText(ai: AIView): string | null {
  if (ai.status === "succeeded" && ai.result) return null;
  if (ai.status === "not_requested") return `AI reasoning was not requested. ${DETERMINISTIC}`;
  if (ai.status === "failed") {
    return `AI reasoning failed${ai.error ? `: ${ai.error}` : ""}. ${DETERMINISTIC}`;
  }
  if (ai.status === "succeeded") return `AI reasoning returned no result. ${DETERMINISTIC}`;
  const reason = ai.skip_reason ?? "unknown";
  return `${SKIP_TEXT[reason] ?? `AI reasoning was skipped (${humanize(reason)}).`} ${DETERMINISTIC}`;
}

const ALIGNMENT_LABEL: Record<string, string> = {
  aligned: "Code matches the stated intent",
  partially_aligned: "Code partially matches the stated intent",
  misaligned: "Code does not match the stated intent",
  unclear: "Alignment unclear",
};

function Citation({ e }: { e: AIEvidence }) {
  const loc = formatLocation(e.file_path, e.line_start, e.line_end);
  return (
    <li className="space-y-1 text-xs">
      <span className="flex flex-wrap items-center gap-1.5">
        {e.finding_id ? <FindingLink id={e.finding_id} /> : null}
        {loc ? <span className="font-mono break-all">{loc}</span> : null}
        {e.package ? <span className="font-mono">{e.package}</span> : null}
      </span>
      {e.quote ? (
        <pre className="overflow-x-auto rounded bg-muted p-1.5 font-mono text-xs whitespace-pre-wrap">{e.quote}</pre>
      ) : null}
    </li>
  );
}

function Insight({ i, escalating }: { i: ValidatedInsight; escalating: boolean }) {
  const rejected = i.status === "rejected";
  return (
    <li
      className="space-y-2 rounded-lg border border-dashed border-violet-400 p-3 text-sm"
      data-status={i.status}
    >
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge variant="outline" className="border-dashed border-violet-400 text-violet-900 dark:text-violet-200">
          <Bot aria-hidden />
          AI hypothesis
        </Badge>
        <span className="font-mono text-xs">{i.id}</span>
        <Badge variant="outline">{humanize(i.type)}</Badge>
        <span className="text-xs text-muted-foreground">
          suggests {i.severity_suggestion} &middot; {i.confidence} confidence
        </span>
        {rejected ? <Badge variant="destructive">Discarded: evidence not verified</Badge> : null}
        {escalating ? <Badge variant="secondary">Raised the verdict</Badge> : null}
      </div>
      <p className="font-medium">{i.title}</p>
      <p className="whitespace-pre-wrap">{i.explanation}</p>
      {rejected && i.rejection_reasons.length > 0 ? (
        <ul className="list-disc pl-5 text-xs text-destructive">
          {i.rejection_reasons.map((r, k) => (
            <li key={k}>{r}</li>
          ))}
        </ul>
      ) : null}
      <div>
        <p className="text-xs text-muted-foreground">
          Evidence citations{!rejected ? " (verified against the analysis)" : ""}
          {i.dropped_references > 0 ? `; ${i.dropped_references} unverifiable reference(s) dropped` : ""}
        </p>
        <ul className="mt-1 space-y-1.5">
          {i.evidence.map((e, k) => (
            <Citation key={k} e={e} />
          ))}
        </ul>
      </div>
      {i.reviewer_questions.length > 0 ? (
        <div>
          <p className="text-xs text-muted-foreground">Questions for the reviewer</p>
          <ul className="list-disc pl-5 text-sm">
            {i.reviewer_questions.map((q, k) => (
              <li key={k}>{q}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </li>
  );
}

function Result({ r }: { r: AIResult }) {
  const [showRejected, setShowRejected] = useState(false);
  const validated = r.insights.filter((i) => i.status === "validated");
  const rejected = r.insights.filter((i) => i.status === "rejected");
  const escalating = new Set(r.escalation_insight_ids);
  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <h3 className="text-sm font-medium">PR intent (AI summary)</h3>
        <p className="text-sm whitespace-pre-wrap">{r.pr_intent_summary}</p>
        <Badge variant="outline">{ALIGNMENT_LABEL[r.intent_alignment] ?? humanize(r.intent_alignment)}</Badge>
      </div>

      {r.escalated_to ? (
        <p className="rounded-md border border-violet-300 bg-violet-50 p-2 text-sm text-violet-950 dark:bg-violet-950 dark:text-violet-100">
          Validated AI reasoning raised the verdict to {VERDICT_LABEL[r.escalated_to]}
          {r.escalation_insight_ids.length > 0 ? ` (${r.escalation_insight_ids.join(", ")})` : ""}.
          Policy caps AI escalation; the AI can never lower a verdict.
        </p>
      ) : null}

      <div className="space-y-2">
        <h3 className="text-sm font-medium">Validated insights ({validated.length})</h3>
        {validated.length === 0 ? (
          <p className="text-sm text-muted-foreground">No insight passed evidence validation.</p>
        ) : (
          <ul className="space-y-2">
            {validated.map((i) => (
              <Insight key={i.id} i={i} escalating={escalating.has(i.id)} />
            ))}
          </ul>
        )}
      </div>

      {r.rejected_claims > 0 || rejected.length > 0 ? (
        <div className="space-y-2">
          <p className="text-sm">
            {r.rejected_claims} AI claim{r.rejected_claims === 1 ? " was" : "s were"} discarded because
            their evidence could not be verified.
          </p>
          {rejected.length > 0 ? (
            <>
              <Button
                variant="outline"
                size="sm"
                aria-expanded={showRejected}
                onClick={() => setShowRejected((s) => !s)}
              >
                {showRejected ? "Hide discarded claims" : `Show discarded claims (${rejected.length})`}
              </Button>
              {showRejected ? (
                <ul className="space-y-2 opacity-80">
                  {rejected.map((i) => (
                    <Insight key={i.id} i={i} escalating={false} />
                  ))}
                </ul>
              ) : null}
            </>
          ) : null}
        </div>
      ) : null}

      {r.recommended_actions.length > 0 ? (
        <div>
          <h3 className="text-sm font-medium">AI-recommended actions</h3>
          <ul className="list-disc space-y-0.5 pl-5 text-sm">
            {r.recommended_actions.map((a, k) => (
              <li key={k}>{a}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {r.uncertainty_notes.length > 0 ? (
        <div>
          <h3 className="text-sm font-medium">Uncertainty</h3>
          <ul className="list-disc space-y-0.5 pl-5 text-sm text-muted-foreground">
            {r.uncertainty_notes.map((n, k) => (
              <li key={k}>{n}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <p className="font-mono text-xs text-muted-foreground">
        model {r.model} &middot; prompt {r.prompt_version} &middot; tokens in {r.usage.input ?? "-"} /
        out {r.usage.output ?? "-"}
        {r.context_truncated ? " · context truncated" : ""}
      </p>
    </div>
  );
}

export function AIPanel({ ai }: { ai: AIView }) {
  const status = aiStatusText(ai);
  return (
    <section aria-labelledby="ai-h" className="space-y-3 rounded-xl border border-dashed border-violet-300 bg-card p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="ai-h" className="text-lg font-semibold">
          AI reasoning
        </h2>
        <Badge variant="outline">{humanize(ai.status)}</Badge>
      </div>
      <p className="text-xs text-muted-foreground">
        AI output is a hypothesis. Only claims whose citations match the analysis are shown, and
        the AI can only raise a verdict up to a policy cap, never lower it.
      </p>
      {status ? (
        <p className={ai.status === "failed" ? "text-sm text-destructive" : "text-sm"}>{status}</p>
      ) : ai.result ? (
        <Result r={ai.result} />
      ) : null}
    </section>
  );
}
