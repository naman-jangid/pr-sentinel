import { SimulatedBadge } from "@/components/report/badges";
import { FindingLinks } from "@/components/report/finding-nav";
import { Badge } from "@/components/ui/badge";
import { formatDate, formatFactor, humanize, scannerLabel } from "@/lib/format";
import type { DependencyChange, PackageMetadata, PackageRisk, PackageSignal } from "@/types/api";

function versionText(d: DependencyChange): string {
  const from = d.old_version ?? "none";
  const to = d.new_version ?? "removed";
  return d.change_type === "added" ? to : d.change_type === "removed" ? from : `${from} → ${to}`;
}

function riskTone(risk: number): string {
  if (risk >= 0.6) return "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-100";
  if (risk >= 0.3) return "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100";
  return "bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-100";
}

function Metadata({ m }: { m: PackageMetadata }) {
  const scripts = Object.entries(m.install_scripts);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="font-medium">Metadata</span>
        {m.source === "fixture" ? (
          <SimulatedBadge />
        ) : (
          <Badge variant="outline">Live registry</Badge>
        )}
        {m.status !== "ok" ? (
          <Badge variant="destructive">
            {m.status === "not_found" ? "Not found in registry" : "Lookup failed"}
          </Badge>
        ) : null}
        {m.error ? <span className="text-destructive">{m.error}</span> : null}
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-4">
        <div>
          <dt className="text-muted-foreground">First published</dt>
          <dd>{formatDate(m.first_published_at)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">This version published</dt>
          <dd>{formatDate(m.version_published_at)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Latest version</dt>
          <dd className="font-mono">{m.latest_version ?? "-"}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Maintainers</dt>
          <dd>
            {m.maintainer_count ?? "-"}
            {m.maintainers_changed ? " (changed recently)" : ""}
          </dd>
        </div>
        <div className="col-span-2 sm:col-span-4">
          <dt className="text-muted-foreground">Source repository</dt>
          {/* Untrusted package metadata: shown as text, never as a link. */}
          <dd className="font-mono break-all">{m.repository_url ?? "none listed"}</dd>
        </div>
      </dl>
      {scripts.length > 0 ? (
        <div className="space-y-1">
          <p className="text-xs text-muted-foreground">
            Install scripts (run automatically on install; PR Sentinel never runs them)
          </p>
          <pre className="max-h-40 overflow-auto rounded bg-muted p-2 font-mono text-xs whitespace-pre-wrap">
            {scripts.map(([k, v]) => `${k}: ${v}`).join("\n")}
          </pre>
        </div>
      ) : m.has_install_scripts === false ? (
        <p className="text-xs text-muted-foreground">No install scripts.</p>
      ) : null}
    </div>
  );
}

function SignalItem({ s }: { s: PackageSignal }) {
  return (
    <li className="space-y-1 rounded-md border p-2" data-simulated={s.simulated ? "true" : undefined}>
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <Badge variant="outline" className="border-amber-400">
          {humanize(s.category)}
        </Badge>
        <span className="font-mono">{s.signal_id}</span>
        <span className="text-muted-foreground">
          &middot; weight {s.weight.toFixed(2)} &middot; {scannerLabel(s.source)}
        </span>
        {s.file_path ? <span className="font-mono text-muted-foreground">&middot; {s.file_path}</span> : null}
        {s.simulated ? <SimulatedBadge /> : null}
      </div>
      <p className="font-mono text-xs break-words whitespace-pre-wrap">{s.evidence}</p>
    </li>
  );
}

function DependencyCard({ d, risk }: { d: DependencyChange; risk: PackageRisk | undefined }) {
  const packageRisk = risk?.package_risk ?? d.package_risk;
  return (
    <li className="space-y-3 rounded-lg border p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <p className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{d.ecosystem}</Badge>
            <span className="font-mono text-sm font-semibold">{d.name}</span>
            <span className="font-mono text-xs text-muted-foreground">{versionText(d)}</span>
          </p>
          <p className="flex flex-wrap gap-1.5 text-xs">
            <Badge variant="outline">{humanize(d.change_type)}</Badge>
            <Badge variant="outline">{d.is_direct ? "direct" : "transitive"}</Badge>
            <Badge variant="outline">{d.is_dev ? "dev dependency" : "runtime dependency"}</Badge>
            {d.manifest_path ? (
              <span className="font-mono text-muted-foreground">{d.manifest_path}</span>
            ) : null}
          </p>
        </div>
        <div className="text-right">
          <Badge className={riskTone(packageRisk)}>package risk {formatFactor(packageRisk)}</Badge>
          {risk?.reach !== null && risk?.reach !== undefined ? (
            <p className="mt-1 text-xs text-muted-foreground">reach {formatFactor(risk.reach)}</p>
          ) : null}
        </div>
      </div>

      <div className="text-xs">
        <span className="text-muted-foreground">Imported by: </span>
        {d.importers.length > 0 ? (
          <span className="font-mono">{d.importers.join(", ")}</span>
        ) : (
          <span className="text-muted-foreground">no importer found in the analysed code</span>
        )}
      </div>

      {d.metadata ? <Metadata m={d.metadata} /> : null}

      {d.signals.length > 0 ? (
        <div className="space-y-1.5">
          <p className="text-xs font-medium">
            Signals to investigate ({d.signals.length})
            <span className="ml-1 font-normal text-muted-foreground">
              heuristics, not proof of malicious behaviour
            </span>
          </p>
          <ul className="space-y-1.5">
            {d.signals.map((s, i) => (
              <SignalItem key={`${s.signal_id}-${i}`} s={s} />
            ))}
          </ul>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">No package signals.</p>
      )}

      {risk && risk.finding_ids.length > 0 ? (
        <p className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
          Findings: <FindingLinks ids={risk.finding_ids} />
        </p>
      ) : null}
    </li>
  );
}

export function DependenciesPanel({
  changes,
  packages,
}: {
  changes: DependencyChange[];
  packages: PackageRisk[];
}) {
  return (
    <section aria-labelledby="deps-h" className="space-y-3 rounded-xl border bg-card p-5">
      <h2 id="deps-h" className="text-lg font-semibold">
        Dependency changes ({changes.length})
      </h2>
      {changes.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No npm or PyPI dependency changes were detected in this PR.
        </p>
      ) : (
        <>
          <p className="text-xs text-muted-foreground">
            Package signals are heuristics that need investigation. On their own they do not prove
            malicious behaviour.
          </p>
          <ul className="space-y-3">
            {changes.map((d) => (
              <DependencyCard
                key={`${d.ecosystem}:${d.name}`}
                d={d}
                risk={packages.find((p) => p.ecosystem === d.ecosystem && p.name === d.name)}
              />
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
