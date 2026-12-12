"use client";

import Link from "next/link";
import { useMemo } from "react";
import { AIPanel } from "@/components/report/ai-panel";
import { BlastRadiusPanel } from "@/components/report/blast-radius-panel";
import { CoverageSection } from "@/components/report/coverage-section";
import { DependenciesPanel } from "@/components/report/dependencies-panel";
import { Dimensions } from "@/components/report/dimensions";
import { FindingNavProvider, type FindingNav } from "@/components/report/finding-nav";
import { FindingSheet } from "@/components/report/finding-sheet";
import { FindingsList } from "@/components/report/findings-list";
import { ReviewHistory } from "@/components/report/review-history";
import { ScannerRuns } from "@/components/report/scanner-runs";
import { SummarySection } from "@/components/report/summary-section";
import { SyntheticDisclosure } from "@/components/report/synthetic-disclosure";
import { VerdictHeader } from "@/components/report/verdict-header";
import { WhyVerdict } from "@/components/report/why-verdict";
import type { ReportView as Report } from "@/types/api";

const SECTIONS: { href: string; label: string }[] = [
  { href: "#why-h", label: "Why" },
  { href: "#findings-h", label: "Findings" },
  { href: "#deps-h", label: "Dependencies" },
  { href: "#blast-h", label: "Blast radius" },
  { href: "#ai-h", label: "AI" },
  { href: "#reviews-h", label: "Reviews" },
  { href: "#coverage-h", label: "Coverage" },
];

export function ReportView({
  report,
  selectedFindingId = null,
  onSelectFinding = () => {},
  reviewToken = null,
}: {
  report: Report;
  /** Display id from the `?finding=` search param. */
  selectedFindingId?: string | null;
  onSelectFinding?: (displayId: string | null) => void;
  reviewToken?: string | null;
}) {
  const analysisId = report.analysis.id;
  const nav = useMemo<FindingNav>(
    () => ({
      known: new Set(report.findings.map((f) => f.display_id)),
      open: (id) => onSelectFinding(id),
    }),
    [report.findings, onSelectFinding],
  );
  const selected = report.findings.find((f) => f.display_id === selectedFindingId) ?? null;

  return (
    <FindingNavProvider value={nav}>
      <div className="space-y-6">
        <SyntheticDisclosure items={report.simulated} />
        <VerdictHeader
          verdict={report.verdict}
          assessment={report.assessment}
          humanOverride={report.human_override}
          analysisId={analysisId}
          reviewToken={reviewToken}
        />
        <nav aria-label="Report sections" className="flex flex-wrap gap-1 text-sm">
          {SECTIONS.map((s) => (
            <a
              key={s.href}
              href={s.href}
              className="rounded-md px-2 py-1 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              {s.label}
            </a>
          ))}
        </nav>
        {!reviewToken ? (
          <p className="text-xs text-muted-foreground">
            Read-only view. Reviewing findings or overriding the verdict needs this analysis&apos;s
            review token, which is stored only in the browser that started the analysis.
          </p>
        ) : null}
        <div className="grid gap-6 lg:grid-cols-2">
          <WhyVerdict assessment={report.assessment} riskGroups={report.risk_groups} />
          <Dimensions assessment={report.assessment} />
        </div>
        <SummarySection summary={report.summary} />
        <FindingsList findings={report.findings} selectedId={selected?.display_id ?? null} />
        <DependenciesPanel
          changes={report.dependency_changes}
          packages={report.assessment.packages}
        />
        <BlastRadiusPanel blast={report.blast_radius} />
        <AIPanel ai={report.ai} />
        <ReviewHistory reviews={report.reviews} />
        <ScannerRuns runs={report.scanner_runs} />
        <CoverageSection coverage={report.assessment.coverage} limitations={report.limitations} />
        <p className="font-mono text-xs text-muted-foreground">
          engine {report.engine_version}
          {report.policy_hash ? (
            <>
              {" "}
              &middot; policy{" "}
              <Link href="/settings" className="underline underline-offset-2 hover:text-foreground">
                {report.policy_hash.slice(0, 19)}
              </Link>
            </>
          ) : null}
        </p>
      </div>
      <FindingSheet
        finding={selected}
        onClose={() => onSelectFinding(null)}
        riskGroups={report.risk_groups}
        reviews={report.reviews}
        analysisId={analysisId}
        reviewToken={reviewToken}
      />
    </FindingNavProvider>
  );
}
