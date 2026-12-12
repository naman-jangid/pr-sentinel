import type { ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/format";
import type { BlastRadius, ChangedSymbol } from "@/types/api";

function Block({ title, count, children }: { title: string; count?: number; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <h3 className="text-sm font-medium">
        {title}
        {count !== undefined ? <span className="text-muted-foreground"> ({count})</span> : null}
      </h3>
      {children}
    </div>
  );
}

function Sensitive({ categories }: { categories: string[] }) {
  return (
    <>
      {categories.map((c) => (
        <Badge
          key={c}
          variant="outline"
          className="border-orange-300 text-orange-900 dark:text-orange-200"
        >
          sensitive: {humanize(c)}
        </Badge>
      ))}
    </>
  );
}

const CHANGE_STYLE: Record<ChangedSymbol["change"], string> = {
  removed: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-100",
  signature_changed: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
  added: "bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-100",
};

function Symbols({ symbols }: { symbols: ChangedSymbol[] }) {
  return (
    <ul className="divide-y rounded-md border text-xs">
      {symbols.map((s, i) => (
        <li key={`${s.file_path}:${s.name}:${i}`} className="flex flex-wrap items-center gap-2 p-2">
          <Badge className={CHANGE_STYLE[s.change]}>{humanize(s.change)}</Badge>
          <span className="font-mono font-medium">{s.name}</span>
          <span className="text-muted-foreground">{s.kind}</span>
          <span className="font-mono text-muted-foreground">{s.file_path}</span>
          {s.before || s.after ? (
            <span className="w-full font-mono break-all text-muted-foreground">
              {s.before ?? "∅"} &rarr; {s.after ?? "∅"}
            </span>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

export function BlastRadiusPanel({ blast }: { blast: BlastRadius | null }) {
  if (!blast) {
    return (
      <section aria-labelledby="blast-h" className="space-y-2 rounded-xl border bg-card p-5">
        <h2 id="blast-h" className="text-lg font-semibold">
          Blast radius
        </h2>
        <p className="text-sm text-muted-foreground">
          The import graph was not built for this analysis, so blast radius is not available.
        </p>
      </section>
    );
  }
  const stats = blast.graph_stats;
  const languages = Object.entries(stats.languages)
    .map(([k, v]) => `${k} ${v}`)
    .join(", ");
  const directDependents = blast.dependents.filter((d) => !d.is_test);
  const testDependents = blast.dependents.filter((d) => d.is_test);

  return (
    <section aria-labelledby="blast-h" className="space-y-4 rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="blast-h" className="text-lg font-semibold">
          Blast radius
        </h2>
        <p className="font-mono text-xs text-muted-foreground">
          {stats.files_parsed} files parsed &middot; {stats.edges} import edges
          {stats.parse_failures > 0 ? ` · ${stats.parse_failures} parse failures` : ""}
          {stats.truncated ? " · graph truncated" : ""}
          {languages ? ` · ${languages}` : ""}
        </p>
      </div>

      <Block title="Changed source files in the graph" count={blast.changed_nodes.length}>
        {blast.changed_nodes.length > 0 ? (
          <ul className="font-mono text-xs">
            {blast.changed_nodes.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">None.</p>
        )}
      </Block>

      {blast.changed_symbols.length > 0 ? (
        <Block title="Changed symbols" count={blast.changed_symbols.length}>
          <Symbols symbols={blast.changed_symbols} />
        </Block>
      ) : null}

      <Block title="Stale dependents" count={blast.stale_dependents.length}>
        {blast.stale_dependents.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No unchanged module still references a removed or changed symbol.
          </p>
        ) : (
          <>
            <p className="text-xs text-muted-foreground">
              Modules not updated in this PR that still use a changed or removed interface.
            </p>
            <ul className="space-y-1.5">
              {blast.stale_dependents.map((s) => (
                <li key={`${s.path}:${s.imports_from}`} className="space-y-1 rounded-md border border-orange-300 p-2 text-xs">
                  <p className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono font-medium">{s.path}</span>
                    {s.is_test ? <Badge variant="outline">test</Badge> : null}
                    <Sensitive categories={s.sensitive_categories} />
                  </p>
                  <p className="text-muted-foreground">
                    imports <span className="font-mono">{s.imports_from}</span>, still uses{" "}
                    <span className="font-mono text-foreground">{s.symbols.join(", ")}</span>{" "}
                    {s.lines.length > 0 ? `at line${s.lines.length > 1 ? "s" : ""} ${s.lines.join(", ")}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          </>
        )}
      </Block>

      <Block title="Dependents" count={blast.dependents.length}>
        {blast.dependents.length === 0 ? (
          <p className="text-sm text-muted-foreground">No module imports the changed files.</p>
        ) : (
          <details open={blast.dependents.length <= 10}>
            <summary className="cursor-pointer text-xs text-muted-foreground">
              {directDependents.length} source, {testDependents.length} test
            </summary>
            <ul className="mt-1 space-y-1 text-xs">
              {blast.dependents.map((d) => (
                <li key={d.path} className="flex flex-wrap items-center gap-1.5">
                  <span className="font-mono">{d.path}</span>
                  <span className="text-muted-foreground">depth {d.depth}</span>
                  {d.is_test ? <Badge variant="outline">test</Badge> : null}
                  <Sensitive categories={d.sensitive_categories} />
                  {d.via_path.length > 2 ? (
                    <span className="w-full pl-3 font-mono text-muted-foreground">
                      via {d.via_path.join(" → ")}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          </details>
        )}
      </Block>

      <Block title="Related tests" count={blast.related_tests.length}>
        {blast.related_tests.length === 0 ? (
          <p className="text-sm text-muted-foreground">No related tests found.</p>
        ) : (
          <ul className="space-y-1 text-xs">
            {blast.related_tests.map((t, i) => (
              <li key={`${t.path}:${t.for_file}:${i}`} className="flex flex-wrap items-center gap-1.5">
                <Badge
                  variant={t.updated ? "secondary" : "outline"}
                  className={t.updated ? undefined : "border-amber-400"}
                >
                  {t.updated ? "updated" : "not updated"}
                </Badge>
                <span className="font-mono">{t.path}</span>
                <span className="text-muted-foreground">
                  covers <span className="font-mono">{t.for_file}</span> ({t.reason === "imports" ? "imports it" : "by name"})
                </span>
              </li>
            ))}
          </ul>
        )}
      </Block>

      {blast.untested_changes.length > 0 ? (
        <Block title="Changed without a related test change" count={blast.untested_changes.length}>
          <ul className="font-mono text-xs">
            {blast.untested_changes.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Block>
      ) : null}

      {blast.sensitive_files.length > 0 ? (
        <Block title="Sensitive files changed" count={blast.sensitive_files.length}>
          <ul className="space-y-1 text-xs">
            {blast.sensitive_files.map((s) => (
              <li key={s.path} className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono">{s.path}</span>
                <Sensitive categories={s.categories} />
                <span className="text-muted-foreground">weight {s.weight.toFixed(2)}</span>
              </li>
            ))}
          </ul>
        </Block>
      ) : null}

      {blast.notes.length > 0 ? (
        <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted-foreground">
          {blast.notes.map((n, i) => (
            <li key={i}>{n}</li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
