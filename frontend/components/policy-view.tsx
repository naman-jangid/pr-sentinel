"use client";

import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/errors";
import { humanize, VERDICT_LABEL } from "@/lib/format";
import { getActivePolicy } from "@/services/api";
import type { Policy, Verdict } from "@/types/api";

const WEIGHT_LABEL: Record<string, string> = {
  vulnerability_severity: "Vulnerability severity",
  exploitability: "Exploitability / reachability",
  dependency_reputation: "Dependency reputation",
  code_change: "Code change risk",
  secret_exposure: "Secret exposure",
  cicd_config: "CI/CD and configuration",
};

function Card({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="space-y-2 rounded-xl border bg-card p-5">
      <h2 className="text-base font-semibold">{title}</h2>
      {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
      {children}
    </section>
  );
}

function isVerdict(v: unknown): v is Verdict {
  return typeof v === "string" && v in VERDICT_LABEL;
}

function RuleList({ rules }: { rules: Record<string, boolean | Verdict | null> }) {
  return (
    <ul className="divide-y text-sm">
      {Object.entries(rules).map(([k, v]) => (
        <li key={k} className="flex items-center justify-between gap-2 py-1.5">
          <span className="font-mono text-xs">{k}</span>
          {v === true ? (
            <Badge variant="secondary">enabled</Badge>
          ) : v === false || v === null ? (
            <Badge variant="outline">disabled</Badge>
          ) : isVerdict(v) ? (
            <Badge variant="secondary">raises to {VERDICT_LABEL[v]}</Badge>
          ) : (
            <span className="text-xs">{String(v)}</span>
          )}
        </li>
      ))}
    </ul>
  );
}

function PolicyDetails({ policy, hash }: { policy: Policy; hash: string }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title="Policy" hint="Analyses record the hash of the policy they were scored with.">
        <dl className="space-y-1 text-sm">
          <div className="flex gap-2">
            <dt className="text-muted-foreground">Name</dt>
            <dd className="font-medium">{policy.name}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Hash</dt>
            <dd className="font-mono text-xs break-all">{hash}</dd>
          </div>
        </dl>
      </Card>
      <Card
        title="Score bands"
        hint="The weighted score maps to a minimum verdict. Gates and floors can raise it further."
      >
        <ul className="space-y-1 text-sm">
          <li>
            score &lt; {policy.bands.review_required}: {VERDICT_LABEL.LOW_RISK}
          </li>
          <li>
            {policy.bands.review_required} &le; score &lt; {policy.bands.high_risk}:{" "}
            {VERDICT_LABEL.REVIEW_REQUIRED}
          </li>
          <li>
            score &ge; {policy.bands.high_risk}: {VERDICT_LABEL.HIGH_RISK}
          </li>
          <li className="text-xs text-muted-foreground">
            {VERDICT_LABEL.BLOCK} is only reached through a gate.
          </li>
        </ul>
      </Card>
      <Card title="Dimension weights" hint="Weights sum to 1. Contribution = weight × dimension score.">
        <ul className="space-y-1.5 text-sm">
          {Object.entries(policy.weights).map(([k, w]) => (
            <li key={k} className="grid grid-cols-[1fr_6rem_3rem] items-center gap-2">
              <span>{WEIGHT_LABEL[k] ?? humanize(k)}</span>
              <span className="h-2 overflow-hidden rounded-full bg-muted">
                <span className="block h-full bg-slate-500" style={{ width: `${w * 100}%` }} />
              </span>
              <span className="text-right font-mono text-xs">{Math.round(w * 100)}%</span>
            </li>
          ))}
        </ul>
      </Card>
      <Card title="AI reasoning" hint="The AI never decides; validated insights can only escalate.">
        <dl className="space-y-1 text-sm">
          <div className="flex gap-2">
            <dt className="text-muted-foreground">Mode</dt>
            <dd>{policy.ai.mode}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-muted-foreground">Escalation cap</dt>
            <dd className="font-medium">{VERDICT_LABEL[policy.ai.max_escalation]}</dd>
          </div>
        </dl>
      </Card>
      <Card title="Gates" hint="A gate sets the verdict to Block when it fires.">
        <RuleList rules={policy.gates} />
      </Card>
      <Card title="Floors" hint="A floor sets a minimum verdict when it fires.">
        <RuleList rules={policy.floors} />
      </Card>
      <Card title="Factors">
        <ul className="space-y-1 text-sm">
          <li>
            Pre-existing findings weight:{" "}
            <span className="font-mono">{policy.factors.preexisting}</span>
          </li>
          <li>
            Secrets in test/example paths weight:{" "}
            <span className="font-mono">{policy.factors.test_path_secret}</span>
          </li>
        </ul>
      </Card>
      <Card title="Blast radius">
        <ul className="space-y-1 text-sm">
          <li>
            Max dependent depth: <span className="font-mono">{policy.blast_radius.max_depth}</span>
          </li>
          <li>
            Stale dependents for High risk:{" "}
            <span className="font-mono">{policy.blast_radius.stale_dependents_high_risk}</span>
          </li>
        </ul>
      </Card>
    </div>
  );
}

export function PolicyView() {
  const q = useQuery({ queryKey: ["policy", "active"], queryFn: getActivePolicy, retry: false });
  if (q.isPending) return <Skeleton className="h-64 w-full" />;
  if (q.isError) {
    return (
      <Alert variant="destructive" role="alert">
        <AlertTitle>Could not load the active policy</AlertTitle>
        <AlertDescription>{errorMessage(q.error)}</AlertDescription>
      </Alert>
    );
  }
  return <PolicyDetails policy={q.data.policy} hash={q.data.hash} />;
}
