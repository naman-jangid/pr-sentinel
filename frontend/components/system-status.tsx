"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useReadiness } from "@/hooks/use-readiness";
import type { ReadinessResponse, ScannerName } from "@/types/api";

const SCANNERS: { key: ScannerName; label: string }[] = [
  { key: "semgrep", label: "Semgrep" },
  { key: "gitleaks", label: "Gitleaks" },
  { key: "osv_scanner", label: "OSV-Scanner" },
  { key: "guarddog", label: "GuardDog" },
];

function badgeVariant(status: string): "secondary" | "destructive" | "outline" {
  if (status === "ok") return "secondary";
  if (status === "unavailable" || status === "error") return "destructive";
  return "outline";
}

function Row({ label, value, status }: { label: string; value: string; status?: string }) {
  return (
    <div className="flex items-center justify-between gap-4 py-1.5 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="flex items-center gap-2 font-mono text-xs">
        <span>{value}</span>
        {status ? <Badge variant={badgeVariant(status)}>{status}</Badge> : null}
      </dd>
    </div>
  );
}

function Details({ data }: { data: ReadinessResponse }) {
  const { database, migrations, scanners } = data.checks;
  return (
    <dl className="divide-y">
      <Row label="Database" value={database.detail ?? ""} status={database.status} />
      <Row
        label="Migrations"
        value={migrations.current ?? "none"}
        status={migrations.status}
      />
      {SCANNERS.map(({ key, label }) => {
        const s = scanners[key];
        return (
          <Row
            key={key}
            label={label}
            value={s.status === "missing" ? "missing" : (s.version ?? "unknown")}
            status={s.status === "error" ? s.status : undefined}
          />
        );
      })}
    </dl>
  );
}

export function SystemStatus() {
  const { data, isPending, isError } = useReadiness();

  return (
    <Card size="sm">
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle>System status</CardTitle>
          {data ? <Badge variant={badgeVariant(data.status)}>{data.status}</Badge> : null}
        </div>
      </CardHeader>
      <CardContent>
        {isPending ? (
          <p className="text-sm text-muted-foreground">Checking backend...</p>
        ) : isError || !data ? (
          <p className="text-sm text-destructive" role="alert">
            Backend unreachable
          </p>
        ) : (
          <>
            <Details data={data} />
            <p className="mt-2 text-xs text-muted-foreground">Backend v{data.version}</p>
          </>
        )}
      </CardContent>
    </Card>
  );
}
