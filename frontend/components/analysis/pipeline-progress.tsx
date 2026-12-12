import { CheckCircle2, Circle, Loader2, MinusCircle, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { formatDuration } from "@/lib/format";
import type { StepStatus, StepView } from "@/types/api";

const ICON: Record<StepStatus, ReactNode> = {
  pending: <Circle className="size-4 text-muted-foreground" aria-hidden />,
  running: <Loader2 className="size-4 animate-spin text-sky-600" aria-hidden />,
  succeeded: <CheckCircle2 className="size-4 text-emerald-600" aria-hidden />,
  failed: <XCircle className="size-4 text-destructive" aria-hidden />,
  skipped: <MinusCircle className="size-4 text-muted-foreground" aria-hidden />,
};

export function PipelineProgress({ steps, defaultOpen }: { steps: StepView[]; defaultOpen: boolean }) {
  return (
    <details open={defaultOpen} className="rounded-xl border bg-card">
      <summary className="cursor-pointer px-4 py-3 text-sm font-medium">
        Pipeline progress
      </summary>
      <ol className="divide-y border-t">
        {steps.map((s) => (
          <li key={s.node} className="flex items-start gap-3 px-4 py-2.5 text-sm">
            <span className="mt-0.5">{ICON[s.status]}</span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span>{s.label}</span>
                <span className="text-xs text-muted-foreground">{s.status}</span>
              </div>
              {s.message ? (
                <p className="text-xs text-muted-foreground">{s.message}</p>
              ) : null}
            </div>
            <span className="font-mono text-xs text-muted-foreground">
              {formatDuration(s.duration_ms)}
            </span>
          </li>
        ))}
      </ol>
    </details>
  );
}
