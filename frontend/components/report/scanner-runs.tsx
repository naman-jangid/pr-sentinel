import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatDuration, humanize, scannerLabel } from "@/lib/format";
import type { ScannerRun } from "@/types/api";

function StatusBadge({ r }: { r: ScannerRun }) {
  if (r.status === "succeeded") return <Badge variant="secondary">succeeded</Badge>;
  if (r.status === "skipped") {
    return <Badge variant="outline">{r.applicable ? "skipped" : "not applicable"}</Badge>;
  }
  return <Badge variant="destructive">{humanize(r.status)}</Badge>;
}

export function ScannerRuns({ runs }: { runs: ScannerRun[] }) {
  return (
    <section aria-labelledby="runs-h" className="space-y-3 rounded-xl border bg-card p-5">
      <h2 id="runs-h" className="text-lg font-semibold">
        Scanner runs
      </h2>
      {runs.length === 0 ? (
        <p className="text-sm text-muted-foreground">No scanner runs were recorded.</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Scanner</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Version</TableHead>
              <TableHead>Duration</TableHead>
              <TableHead className="text-right">Findings</TableHead>
              <TableHead>Reason</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {runs.map((r) => (
              <TableRow key={r.scanner}>
                <TableCell className="font-medium">{scannerLabel(r.scanner)}</TableCell>
                <TableCell>
                  <StatusBadge r={r} />
                </TableCell>
                <TableCell className="font-mono text-xs whitespace-normal">{r.tool_version ?? "-"}</TableCell>
                <TableCell className="font-mono text-xs">{formatDuration(r.duration_ms)}</TableCell>
                <TableCell className="text-right tabular-nums">{r.findings_count}</TableCell>
                <TableCell className="text-xs whitespace-normal text-muted-foreground">
                  {r.reason ?? ""}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  );
}
