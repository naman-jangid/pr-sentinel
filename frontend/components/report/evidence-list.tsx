import { formatLocation, humanize, scannerLabel } from "@/lib/format";
import { FindingLink } from "@/components/report/finding-nav";
import type { EvidenceRef } from "@/types/api";

/** Evidence is untrusted text: rendered as plain text only (snippets in <pre>). */
function EvidenceItem({ e }: { e: EvidenceRef }) {
  const loc = formatLocation(e.file_path, e.line_start, e.line_end);
  return (
    <li className="space-y-1 rounded-md border p-2">
      <p className="text-sm break-words whitespace-pre-wrap">{e.detail}</p>
      <p className="flex flex-wrap items-center gap-x-1.5 text-xs text-muted-foreground">
        <span>{humanize(e.kind)}</span>
        <span>&middot; {scannerLabel(e.source)}</span>
        {loc ? (
          <>
            &middot; <span className="font-mono break-all">{loc}</span>
          </>
        ) : null}
        {e.package ? (
          <>
            &middot; <span className="font-mono">{e.package}</span>
          </>
        ) : null}
        {e.related_finding_id ? (
          <>
            &middot; related <FindingLink id={e.related_finding_id} />
          </>
        ) : null}
      </p>
      {e.snippet ? (
        <pre className="max-h-64 overflow-auto rounded bg-muted p-2 font-mono text-xs">{e.snippet}</pre>
      ) : null}
    </li>
  );
}

export function EvidenceList({ evidence }: { evidence: EvidenceRef[] }) {
  if (evidence.length === 0) {
    return <p className="text-sm text-muted-foreground">No evidence attached.</p>;
  }
  return (
    <ul className="space-y-2">
      {evidence.map((e, i) => (
        <EvidenceItem key={i} e={e} />
      ))}
    </ul>
  );
}
