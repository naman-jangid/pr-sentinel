import { CoverageSection } from "@/components/report/coverage-section";
import { FindingsList } from "@/components/report/findings-list";
import { ScannerRuns } from "@/components/report/scanner-runs";
import { ScoreSection } from "@/components/report/score-section";
import { SummarySection } from "@/components/report/summary-section";
import { TriggeredRules } from "@/components/report/triggered-rules";
import { VerdictBanner } from "@/components/report/verdict-banner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { ReportView as Report } from "@/types/api";

export function ReportView({ report }: { report: Report }) {
  return (
    <div className="space-y-6">
      {report.simulated.length > 0 ? (
        <Alert role="note" className="border-violet-300 bg-violet-50 text-violet-900">
          <AlertTitle>Synthetic demo scenario</AlertTitle>
          <AlertDescription>
            <p>This is not a real pull request. Simulated items:</p>
            <ul className="mt-1 list-disc pl-5">
              {report.simulated.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      ) : null}
      <VerdictBanner verdict={report.verdict} />
      <ScoreSection assessment={report.assessment} />
      <TriggeredRules triggers={report.assessment.triggers} />
      <SummarySection summary={report.summary} />
      <FindingsList findings={report.findings} />
      <ScannerRuns runs={report.scanner_runs} />
      <CoverageSection
        coverage={report.assessment.coverage}
        limitations={report.limitations}
        ai={report.ai}
      />
      <p className="text-xs text-muted-foreground">Engine {report.engine_version}</p>
    </div>
  );
}
