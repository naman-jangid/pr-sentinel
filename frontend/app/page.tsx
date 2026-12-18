import { AIModeSelect } from "@/components/ai-mode-select";
import { DemoScenarios } from "@/components/demo-scenarios";
import { FeatureCard } from "@/components/feature-card";
import { PrUrlForm } from "@/components/pr-url-form";
import { SystemStatus } from "@/components/system-status";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-12 px-6 py-12 sm:py-16">
      <section className="relative overflow-hidden rounded-2xl border bg-card px-6 py-10 sm:px-10 sm:py-14">
        {/* Soft violet-to-sky wash behind the hero (DESIGN.md "atmospheric backdrop"). */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_80%_at_100%_0%,rgb(201_180_250/0.45),transparent_70%),radial-gradient(40%_60%_at_80%_100%,rgb(150_200_240/0.25),transparent_70%)] dark:bg-[radial-gradient(60%_80%_at_100%_0%,rgb(111_91_214/0.35),transparent_70%),radial-gradient(40%_60%_at_80%_100%,rgb(21_85_85/0.35),transparent_70%)]"
        />
        <div className="relative max-w-3xl space-y-6">
          <h1 className="text-4xl font-[540] tracking-tight text-primary sm:text-[3.5rem]">
            Know the risk
            <br />
            before you merge.
          </h1>
          <p className="max-w-2xl text-base text-muted-foreground">
            Context-aware pull request security intelligence that helps engineering teams
            understand what changed, why it matters and what to investigate before merging.
          </p>
          <PrUrlForm />
          <AIModeSelect />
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
