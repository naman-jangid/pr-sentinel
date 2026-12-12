"use client";

import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import {
  CategoryText,
  IntroducedBadge,
  ProvenanceBadge,
  ReviewStatusBadge,
  SEVERITY_RANK,
  SeverityBadge,
} from "@/components/report/badges";
import { useFindingNav } from "@/components/report/finding-nav";
import { formatLocation } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Finding } from "@/types/api";

/** Pre-existing findings are collapsed when there are more than this many. */
export const PRE_EXISTING_COLLAPSE_AT = 5;

export interface FindingGroups {
  /** Active findings introduced by the PR or of unknown origin. */
  current: Finding[];
  /** Active findings that already existed on the base branch. */
  preExisting: Finding[];
  /** Reviewed as false positive. */
  dismissed: Finding[];
  /** Reviewed as accepted risk. */
  accepted: Finding[];
}

function idNumber(f: Finding): number {
  const n = Number.parseInt(f.display_id.replace(/\D/g, ""), 10);
  return Number.isFinite(n) ? n : 0;
}

function bySeverity(a: Finding, b: Finding): number {
  return SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity] || idNumber(a) - idNumber(b);
}

export function groupFindings(findings: Finding[]): FindingGroups {
  const groups: FindingGroups = { current: [], preExisting: [], dismissed: [], accepted: [] };
  for (const f of findings) {
    if (f.review_status === "false_positive") groups.dismissed.push(f);
    else if (f.review_status === "accepted_risk") groups.accepted.push(f);
    else if (f.introduced === "pre_existing") groups.preExisting.push(f);
    else groups.current.push(f);
  }
  groups.current.sort(bySeverity);
  groups.preExisting.sort(bySeverity);
  groups.dismissed.sort(bySeverity);
  groups.accepted.sort(bySeverity);
  return groups;
}

function FindingRow({ f, selected }: { f: Finding; selected: boolean }) {
  const nav = useFindingNav();
  const loc = formatLocation(f.file_path, f.line_start);
  return (
    <li>
      <button
        type="button"
        onClick={() => nav.open(f.display_id)}
        aria-current={selected ? "true" : undefined}
        className={cn(
          "group flex w-full items-start gap-3 rounded-lg border bg-card p-3 text-left hover:bg-muted/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
          f.provenance === "ai_hypothesis" && "border-dashed",
          selected && "border-foreground/40 bg-muted/50",
        )}
      >
        <span className="mt-0.5 w-8 shrink-0 font-mono text-xs font-semibold">{f.display_id}</span>
        <span className="min-w-0 flex-1 space-y-1">
          <span className="flex flex-wrap items-center gap-1.5">
            <SeverityBadge severity={f.severity} />
            <ProvenanceBadge provenance={f.provenance} />
            <ReviewStatusBadge status={f.review_status} />
            <IntroducedBadge introduced={f.introduced} />
            <CategoryText category={f.category} />
          </span>
          <span className="block text-sm font-medium break-words">{f.title}</span>
          {loc || f.package_name ? (
            <span className="block truncate font-mono text-xs text-muted-foreground">
              {loc ?? `${f.package_ecosystem ?? ""}:${f.package_name ?? ""}`}
            </span>
          ) : null}
        </span>
        <ChevronRight
          aria-hidden
          className="mt-1 size-4 shrink-0 text-muted-foreground group-hover:text-foreground"
        />
      </button>
    </li>
  );
}

function Rows({ items, selectedId }: { items: Finding[]; selectedId: string | null }) {
  return (
    <ul className="space-y-1.5">
      {items.map((f) => (
        <FindingRow key={f.id} f={f} selected={f.display_id === selectedId} />
      ))}
    </ul>
  );
}

function Group({
  title,
  hint,
  count,
  defaultOpen,
  children,
}: {
  title: string;
  hint: string;
  count: number;
  defaultOpen: boolean;
  children: ReactNode;
}) {
  if (count === 0) return null;
  return (
    <details open={defaultOpen} className="group/details rounded-xl border bg-card/50">
      <summary className="cursor-pointer px-4 py-2.5 text-sm font-medium">
        {title} ({count})
        <span className="ml-2 text-xs font-normal text-muted-foreground">{hint}</span>
      </summary>
      <div className="border-t p-2">{children}</div>
    </details>
  );
}

export function FindingsList({
  findings,
  selectedId = null,
}: {
  findings: Finding[];
  selectedId?: string | null;
}) {
  const g = groupFindings(findings);
  return (
    <section aria-labelledby="findings-h" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="findings-h" className="text-lg font-semibold">
          Findings ({findings.length})
        </h2>
        <p className="text-xs text-muted-foreground">Select a finding for evidence and review.</p>
      </div>
      {findings.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No findings were reported by the scanners and rules that ran. See coverage for what was
          analysed.
        </p>
      ) : (
        <>
          {g.current.length > 0 ? (
            <Rows items={g.current} selectedId={selectedId} />
          ) : (
            <p className="text-sm text-muted-foreground">No active findings introduced by this PR.</p>
          )}
          <Group
            title="Pre-existing findings"
            hint="already on the base branch; weighted down, never trigger gates or floors"
            count={g.preExisting.length}
            defaultOpen={g.preExisting.length <= PRE_EXISTING_COLLAPSE_AT}
          >
            <Rows items={g.preExisting} selectedId={selectedId} />
          </Group>
          <Group
            title="Dismissed"
            hint="marked false positive by a reviewer; excluded from score, gates and floors"
            count={g.dismissed.length}
            defaultOpen={false}
          >
            <Rows items={g.dismissed} selectedId={selectedId} />
          </Group>
          <Group
            title="Accepted risks"
            hint="accepted by a reviewer; still scored, excluded from gates and floors"
            count={g.accepted.length}
            defaultOpen={false}
          >
            <Rows items={g.accepted} selectedId={selectedId} />
          </Group>
        </>
      )}
    </section>
  );
}
