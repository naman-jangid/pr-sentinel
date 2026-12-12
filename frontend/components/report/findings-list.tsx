import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { EvidenceRef, Finding, Provenance, Severity } from "@/types/api";

const SEVERITY_STYLE: Record<Severity, string> = {
  critical: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-100",
  high: "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-100",
  medium: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
  low: "bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-100",
  info: "bg-slate-50 text-slate-600 dark:bg-slate-900 dark:text-slate-300",
};

export function ProvenanceBadge({ provenance }: { provenance: Provenance }) {
  if (provenance === "scanner") return <Badge variant="default">Scanner</Badge>;
  if (provenance === "heuristic") return <Badge variant="outline">Heuristic</Badge>;
  return (
    <Badge variant="outline" className="border-dashed">
      AI hypothesis
      <span className="font-normal text-muted-foreground"> · not scanner-verified</span>
    </Badge>
  );
}

function location(path: string | null, start: number | null, end?: number | null): string | null {
  if (!path) return null;
  if (start === null) return path;
  return end !== null && end !== undefined && end !== start
    ? `${path}:${start}-${end}`
    : `${path}:${start}`;
}

function Evidence({ e }: { e: EvidenceRef }) {
  const loc = location(e.file_path, e.line_start, e.line_end);
  return (
    <li className="space-y-1 rounded-md border p-2">
      <p className="text-sm">{e.detail}</p>
      <p className="text-xs text-muted-foreground">
        {humanize(e.kind)} · {e.source}
        {loc ? <> · <span className="font-mono">{loc}</span></> : null}
        {e.package ? <> · <span className="font-mono">{e.package}</span></> : null}
      </p>
      {e.snippet ? (
        <pre className="overflow-x-auto rounded bg-muted p-2 font-mono text-xs">{e.snippet}</pre>
      ) : null}
    </li>
  );
}

function FindingItem({ f }: { f: Finding }) {
  const loc = location(f.file_path, f.line_start);
  return (
    <li
      className={cn(
        "rounded-lg border bg-card",
        f.provenance === "ai_hypothesis" && "border-dashed",
      )}
    >
      <details>
        <summary className="cursor-pointer space-y-1 p-3">
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs font-semibold">{f.display_id}</span>
            <Badge className={SEVERITY_STYLE[f.severity]}>{f.severity}</Badge>
            <ProvenanceBadge provenance={f.provenance} />
            {f.review_status === "confirmed" ? <Badge variant="secondary">Human-confirmed</Badge> : null}
            <Badge variant="outline">{f.introduced === "pre_existing" ? "pre-existing" : f.introduced}</Badge>
            <span className="text-xs text-muted-foreground">{humanize(f.category)}</span>
          </span>
          <span className="block text-sm font-medium">{f.title}</span>
          <span className="block text-xs text-muted-foreground">
            {loc ? <span className="font-mono">{loc}</span> : null}
            {loc ? " · " : null}
            sources: {f.sources.join(", ")}
          </span>
        </summary>
        <div className="space-y-3 border-t p-3 text-sm">
          <p className="whitespace-pre-wrap">{f.description}</p>
          {f.remediation ? (
            <div>
              <h4 className="text-xs font-medium text-muted-foreground">Remediation</h4>
              <p className="whitespace-pre-wrap">{f.remediation}</p>
            </div>
          ) : null}
          <div>
            <h4 className="mb-1 text-xs font-medium text-muted-foreground">Evidence</h4>
            <ul className="space-y-2">
              {f.evidence.map((e, i) => (
                <Evidence key={i} e={e} />
              ))}
            </ul>
          </div>
        </div>
      </details>
    </li>
  );
}

export function FindingsList({ findings }: { findings: Finding[] }) {
  return (
    <section aria-labelledby="findings-h" className="space-y-3">
      <h2 id="findings-h" className="text-lg font-semibold">
        Findings ({findings.length})
      </h2>
      {findings.length === 0 ? (
        <p className="text-sm text-muted-foreground">No findings were reported.</p>
      ) : (
        <ul className="space-y-2">
          {findings.map((f) => (
            <FindingItem key={f.id} f={f} />
          ))}
        </ul>
      )}
    </section>
  );
}
