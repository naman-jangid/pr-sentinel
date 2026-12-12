"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { PipelineProgress } from "@/components/analysis/pipeline-progress";
import { PrHeader } from "@/components/analysis/pr-header";
import { ReportView } from "@/components/report/report-view";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/errors";
import { getAnalysis, getReport } from "@/services/api";

export function AnalysisPage({ id }: { id: string }) {
  const analysis = useQuery({
    queryKey: ["analysis", id],
    queryFn: () => getAnalysis(id),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "running" ? 2000 : false;
    },
    retry: false,
  });
  const completed = analysis.data?.status === "completed";
  const report = useQuery({
    queryKey: ["report", id],
    queryFn: () => getReport(id),
    enabled: completed,
    staleTime: Infinity,
    retry: false,
  });

  const a = analysis.data;

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6 px-6 py-8">
      <nav>
        <Link href="/" className="text-sm text-muted-foreground hover:text-foreground">
          &larr; PR Sentinel
        </Link>
      </nav>

      {analysis.isPending ? <Skeleton className="h-24 w-full" /> : null}
      {analysis.isError ? (
        <Alert variant="destructive" role="alert">
          <AlertTitle>Could not load analysis</AlertTitle>
          <AlertDescription>{errorMessage(analysis.error)}</AlertDescription>
        </Alert>
      ) : null}

      {a ? (
        <>
          <PrHeader pr={a.pr} />
          {a.status === "queued" || a.status === "running" ? (
            <p className="text-sm text-muted-foreground" aria-live="polite">
              Analysis {a.status}...
            </p>
          ) : null}
          {a.status === "failed" ? (
            <Alert variant="destructive" role="alert">
              <AlertTitle>Analysis failed{a.error ? `: ${a.error.code}` : ""}</AlertTitle>
              <AlertDescription>
                {a.error?.message ?? "No further details were provided."}{" "}
                <Link href="/" className="underline underline-offset-4">
                  Back to home
                </Link>
              </AlertDescription>
            </Alert>
          ) : null}
          <PipelineProgress steps={a.steps} defaultOpen={a.status !== "completed"} />
        </>
      ) : null}

      {completed && report.isPending ? <Skeleton className="h-64 w-full" /> : null}
      {report.isError ? (
        <Alert variant="destructive" role="alert">
          <AlertTitle>Could not load report</AlertTitle>
          <AlertDescription>{errorMessage(report.error)}</AlertDescription>
        </Alert>
      ) : null}
      {report.data ? <ReportView report={report.data} /> : null}
    </main>
  );
}
