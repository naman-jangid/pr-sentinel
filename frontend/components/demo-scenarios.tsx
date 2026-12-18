"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { readAIMode } from "@/lib/ai-mode";
import { errorMessage } from "@/lib/errors";
import { storeReviewToken } from "@/lib/review-token";
import { createDemoAnalysis, listDemoScenarios } from "@/services/api";

export function DemoScenarios() {
  const router = useRouter();
  const [runningKey, setRunningKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { data, isPending, isError } = useQuery({
    queryKey: ["demo-scenarios"],
    queryFn: listDemoScenarios,
    retry: false,
  });

  async function run(key: string) {
    setError(null);
    setRunningKey(key);
    try {
      const res = await createDemoAnalysis(key, readAIMode());
      storeReviewToken(res.analysis_id, res.review_token);
      router.push(`/analyses/${res.analysis_id}`);
    } catch (err) {
      setError(errorMessage(err));
      setRunningKey(null);
    }
  }

  return (
    <section aria-labelledby="demo-heading" className="space-y-3">
      <div>
        <h2 id="demo-heading" className="text-lg font-semibold tracking-tight">
          Try a demo scenario
        </h2>
        <p className="text-sm text-muted-foreground">
          Synthetic pull requests that run through the same pipeline. No GitHub access needed.
        </p>
      </div>
      {isPending ? <p className="text-sm text-muted-foreground">Loading scenarios...</p> : null}
      {isError ? (
        <p className="text-sm text-muted-foreground">Demo scenarios are unavailable right now.</p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
      {data ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {data.map((s) => (
            <Card key={s.key} size="sm">
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <CardTitle>{s.title}</CardTitle>
                  <Badge variant="outline">Synthetic</Badge>
                </div>
              </CardHeader>
              <CardContent className="flex h-full flex-col justify-between gap-3">
                <p className="text-sm text-muted-foreground">{s.description}</p>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={runningKey !== null}
                  onClick={() => void run(s.key)}
                >
                  {runningKey === s.key ? "Starting..." : "Run demo"}
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : null}
    </section>
  );
}
