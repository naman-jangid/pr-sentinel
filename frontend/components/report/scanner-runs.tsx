import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatDuration } from "@/lib/format";
import type { ScannerRun } from "@/types/api";

export function ScannerRuns({ runs }: { runs: ScannerRun[] }) {
  return (
    <section aria-labelledby="runs-h" className="space-y-3 rounded-xl border bg-card p-5">
      <h2 id="runs-h" className="text-lg font-semibold">
        Scanner runs
      </h2>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Scanner</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Version</TableHead>
            <TableHead>Duration</TableHead>
            <TableHead>Findings</TableHead>
            <TableHead>Reason</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {runs.map((r) => (
            <TableRow key={r.scanner}>
              <TableCell className="font-medium">{r.scanner}</TableCell>
              <TableCell>
                <Badge variant={r.status === "succeeded" ? "secondary" : r.status === "skipped" ? "outline" : "destructive"}>
                  {r.status}
                </Badge>
              </TableCell>
              <TableCell className="font-mono text-xs">{r.tool_version ?? "-"}</TableCell>
              <TableCell className="font-mono text-xs">{formatDuration(r.duration_ms)}</TableCell>
              <TableCell>{r.findings_count}</TableCell>
              <TableCell className="whitespace-normal text-xs text-muted-foreground">
                {r.reason ?? ""}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  );
}
