"use client";

import type { ReactNode } from "react";
import {
  IntroducedBadge,
  ProvenanceBadge,
  ReviewStatusBadge,
  reviewStatusLabel,
  SeverityBadge,
} from "@/components/report/badges";
import { EvidenceList } from "@/components/report/evidence-list";
import { ReviewHistoryList } from "@/components/report/review-history";
import { FindingReviewForm } from "@/components/report/review-forms";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { formatFactor, formatLocation, humanize, scannerLabel } from "@/lib/format";
import type { Finding, ReviewView, RiskGroup } from "@/types/api";

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm break-words">{children}</dd>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-1.5">
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{title}</h3>
      {children}
    </section>
  );
}

const INTRODUCED_HELP: Record<Finding["introduced"], string> = {
  introduced: "Introduced by this PR (its location intersects the PR's diff).",
  pre_existing: "Already present on the base branch; weighted down and never triggers gates.",
  unknown: "Could not be tied to the diff; scored at half weight.",
};

function FindingDetail({
  f,
  riskGroups,
  reviews,
  analysisId,
  reviewToken,
}: {
  f: Finding;
  riskGroups: RiskGroup[];
  reviews: ReviewView[];
  analysisId: string;
  reviewToken: string | null;
}) {
  const loc = formatLocation(f.file_path, f.line_start, f.line_end);
  const groups = riskGroups.filter((g) => g.finding_ids.includes(f.display_id));
  const history = reviews.filter((r) => r.finding_id === f.display_id);
  return (
    <div className="space-y-5 px-4 pb-6">
      <div className="flex flex-wrap items-center gap-1.5">
        <SeverityBadge severity={f.severity} />
        <ProvenanceBadge provenance={f.provenance} />
        <ReviewStatusBadge status={f.review_status} />
        <IntroducedBadge introduced={f.introduced} />
      </div>

      {f.provenance === "heuristic" ? (
        <p className="rounded-md border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900 dark:bg-amber-950 dark:text-amber-100">
          Heuristic signal: it needs investigation and does not prove a vulnerability or malicious
          behaviour.
        </p>
      ) : null}
      {f.provenance === "ai_hypothesis" ? (
        <p className="rounded-md border border-dashed border-violet-400 p-2 text-xs">
          AI hypothesis: its citations were validated against the analysis, but no scanner
          confirmed it.
        </p>
      ) : null}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
        <Field label="Category">{humanize(f.category)}</Field>
        <Field label="Confidence">{f.confidence}</Field>
        <Field label="Sources">{f.sources.map(scannerLabel).join(", ")}</Field>
        {f.rule_id ? (
          <Field label="Rule">
            <span className="font-mono text-xs">{f.rule_id}</span>
          </Field>
        ) : null}
        {loc ? (
          <Field label="Location">
            <span className="font-mono text-xs break-all">{loc}</span>
          </Field>
        ) : null}
        {f.package_name ? (
          <Field label="Package">
            <span className="font-mono text-xs">
              {f.package_ecosystem}:{f.package_name}
              {f.package_version ? `@${f.package_version}` : ""}
            </span>
          </Field>
        ) : null}
        {f.vulnerability_id ? (
          <Field label="Vulnerability">
            <span className="font-mono text-xs">
              {f.vulnerability_id}
              {f.vulnerability_aliases.length > 0 ? ` (${f.vulnerability_aliases.join(", ")})` : ""}
            </span>
          </Field>
        ) : null}
        {f.signal_weight !== null ? (
          <Field label="Signal weight">{formatFactor(f.signal_weight)}</Field>
        ) : null}
        {f.reach !== null ? <Field label="Reach (import-level)">{formatFactor(f.reach)}</Field> : null}
        <Field label="Origin">{INTRODUCED_HELP[f.introduced]}</Field>
        <Field label="Review status">{reviewStatusLabel(f.review_status)}</Field>
        {f.ai_validation ? <Field label="AI validation">{f.ai_validation}</Field> : null}
        {groups.length > 0 ? (
          <Field label="Risk groups">{groups.map((g) => `${g.id} ${g.title}`).join("; ")}</Field>
        ) : null}
      </dl>

      <Section title="Description">
        <p className="text-sm whitespace-pre-wrap">{f.description}</p>
      </Section>

      {f.remediation ? (
        <Section title="Remediation">
          <p className="text-sm whitespace-pre-wrap">{f.remediation}</p>
        </Section>
      ) : null}

      <Section title={`Evidence (${f.evidence.length})`}>
        <EvidenceList evidence={f.evidence} />
      </Section>

      <Section title="Human review">
        {history.length > 0 ? <ReviewHistoryList reviews={history} compact /> : null}
        {reviewToken ? (
          <FindingReviewForm analysisId={analysisId} token={reviewToken} findingId={f.display_id} />
        ) : (
          <p className="text-sm text-muted-foreground">
            Reviewing needs this analysis&apos;s review token, which is kept only in the browser
            that started the analysis.
          </p>
        )}
      </Section>
    </div>
  );
}

export function FindingSheet({
  finding,
  onClose,
  riskGroups,
  reviews,
  analysisId,
  reviewToken,
}: {
  finding: Finding | null;
  onClose: () => void;
  riskGroups: RiskGroup[];
  reviews: ReviewView[];
  analysisId: string;
  reviewToken: string | null;
}) {
  return (
    <Sheet
      open={finding !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <SheetContent side="right" className="w-full overflow-y-auto data-[side=right]:sm:max-w-xl">
        {finding ? (
          <>
            <SheetHeader className="pr-12">
              <SheetTitle>
                <span className="mr-2 font-mono">{finding.display_id}</span>
                {finding.title}
              </SheetTitle>
              <SheetDescription>Finding detail, evidence and review</SheetDescription>
            </SheetHeader>
            <FindingDetail
              f={finding}
              riskGroups={riskGroups}
              reviews={reviews}
              analysisId={analysisId}
              reviewToken={reviewToken}
            />
          </>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
