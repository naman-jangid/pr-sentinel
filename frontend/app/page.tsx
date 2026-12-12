import { DemoScenarios } from "@/components/demo-scenarios";
import { FeatureCard } from "@/components/feature-card";
import { PrUrlForm } from "@/components/pr-url-form";
import { SystemStatus } from "@/components/system-status";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-12 px-6 py-12 sm:py-16">
      <header>
        <p className="text-lg font-semibold tracking-tight">PR Sentinel</p>
        <p className="text-xs text-muted-foreground">
          Don&apos;t just scan code. Understand the risk.
        </p>
      </header>

      <section>
        <div className="max-w-3xl space-y-6">
          <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">
            Know the risk before you merge.
          </h1>
          <p className="max-w-2xl text-base text-muted-foreground">
            Context-aware pull request security intelligence that helps engineering teams
            understand what changed, why it matters and what to investigate before merging.
          </p>
          <PrUrlForm />
          <p className="text-sm text-muted-foreground">
            No signup required for public repositories.
          </p>
        </div>
      </section>

      <DemoScenarios />

      <section className="grid gap-4 sm:grid-cols-3">
        <FeatureCard title="Security scanners">
          Runs Semgrep, Gitleaks, OSV-Scanner and GuardDog and correlates their results.
        </FeatureCard>
        <FeatureCard title="Repository blast radius">
          Maps changed files through the repository import graph to show what else a change can reach.
        </FeatureCard>
        <FeatureCard title="Evidence-backed AI reasoning">
          Adds contextual reasoning that must cite evidence from the analysis, alongside a deterministic risk engine.
        </FeatureCard>
      </section>

      <section className="max-w-sm">
        <SystemStatus />
      </section>
    </main>
  );
}
