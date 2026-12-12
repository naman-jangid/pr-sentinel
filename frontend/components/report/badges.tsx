import { Bot, Radar, ScanSearch, UserCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Introduced, Provenance, ReviewStatus, Severity } from "@/types/api";

export const SEVERITY_STYLE: Record<Severity, string> = {
  critical: "bg-red-100 text-red-900 dark:bg-red-950 dark:text-red-100",
  high: "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-100",
  medium: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
  low: "bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-100",
  info: "bg-slate-50 text-slate-600 dark:bg-slate-900 dark:text-slate-300",
};

export const SEVERITY_RANK: Record<Severity, number> = {
  critical: 4,
  high: 3,
  medium: 2,
  low: 1,
  info: 0,
};

function isSeverity(value: string): value is Severity {
  return value in SEVERITY_STYLE;
}

export function SeverityBadge({ severity }: { severity: string }) {
  return (
    <Badge className={isSeverity(severity) ? SEVERITY_STYLE[severity] : SEVERITY_STYLE.info}>
      {severity}
    </Badge>
  );
}

/**
 * The four provenance types must stay visually distinct: scanner (solid), heuristic
 * (amber outline), AI hypothesis (dashed violet) and human-confirmed (sky, separate badge).
 */
export function ProvenanceBadge({ provenance }: { provenance: Provenance }) {
  if (provenance === "scanner") {
    return (
      <Badge variant="default" data-provenance="scanner">
        <ScanSearch aria-hidden />
        Scanner
      </Badge>
    );
  }
  if (provenance === "heuristic") {
    return (
      <Badge
        variant="outline"
        data-provenance="heuristic"
        className="border-amber-400 text-amber-900 dark:text-amber-200"
      >
        <Radar aria-hidden />
        Heuristic
      </Badge>
    );
  }
  return (
    <Badge
      variant="outline"
      data-provenance="ai_hypothesis"
      className="border-dashed border-violet-400 text-violet-900 dark:text-violet-200"
    >
      <Bot aria-hidden />
      AI hypothesis
      <span className="font-normal opacity-80"> · not scanner-verified</span>
    </Badge>
  );
}

export function HumanConfirmedBadge() {
  return (
    <Badge
      data-provenance="human_confirmed"
      className="bg-sky-100 text-sky-900 dark:bg-sky-950 dark:text-sky-100"
    >
      <UserCheck aria-hidden />
      Human-confirmed
    </Badge>
  );
}

const REVIEW_LABEL: Record<ReviewStatus, string> = {
  unreviewed: "Unreviewed",
  confirmed: "Human-confirmed",
  false_positive: "Dismissed: false positive",
  accepted_risk: "Accepted risk",
  needs_investigation: "Needs investigation",
};

export function reviewStatusLabel(status: ReviewStatus): string {
  return REVIEW_LABEL[status];
}

/** Review status; "confirmed" renders as the human-confirmed provenance badge. */
export function ReviewStatusBadge({ status }: { status: ReviewStatus }) {
  if (status === "unreviewed") return null;
  if (status === "confirmed") return <HumanConfirmedBadge />;
  return (
    <Badge
      variant="outline"
      className={cn(status === "needs_investigation" && "border-amber-400")}
    >
      {REVIEW_LABEL[status]}
    </Badge>
  );
}

export function IntroducedBadge({ introduced }: { introduced: Introduced }) {
  const label =
    introduced === "introduced"
      ? "Introduced by PR"
      : introduced === "pre_existing"
        ? "Pre-existing"
        : "Origin unknown";
  return (
    <Badge variant={introduced === "introduced" ? "secondary" : "outline"}>{label}</Badge>
  );
}

export function SimulatedBadge() {
  return (
    <Badge
      variant="outline"
      data-simulated="true"
      className="border-violet-400 bg-violet-50 text-violet-900 dark:bg-violet-950 dark:text-violet-100"
    >
      Simulated (fixture)
    </Badge>
  );
}

export function CategoryText({ category }: { category: string }) {
  return <span className="text-xs text-muted-foreground">{humanize(category)}</span>;
}
