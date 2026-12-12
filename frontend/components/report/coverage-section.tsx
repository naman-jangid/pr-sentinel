import type { AIView, Coverage } from "@/types/api";

function Bullets({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div>
      <h3 className="mb-1 text-sm font-medium">{title}</h3>
      <ul className="list-disc space-y-0.5 pl-5 text-sm">
        {items.map((it, i) => (
          <li key={i}>{it}</li>
        ))}
      </ul>
    </div>
  );
}

function aiText(ai: AIView): string {
  switch (ai.status) {
    case "succeeded":
      return "AI reasoning ran and its output was evidence-validated.";
    case "failed":
      return `AI reasoning failed${ai.skip_reason ? `: ${ai.skip_reason}` : ""}`;
    case "not_requested":
      return "AI reasoning was not requested.";
    default:
      return `AI reasoning not run${ai.skip_reason ? `: ${ai.skip_reason}` : ""}`;
  }
}

export function CoverageSection({
  coverage,
  limitations,
  ai,
}: {
  coverage: Coverage;
  limitations: string[];
  ai: AIView;
}) {
  return (
    <section aria-labelledby="coverage-h" className="space-y-4 rounded-xl border bg-card p-5">
      <h2 id="coverage-h" className="text-lg font-semibold">
        Coverage and limitations
      </h2>
      <p className="text-sm">
        Coverage level: <span className="font-medium">{coverage.level}</span>
      </p>
      <Bullets title="Analysed" items={coverage.analysed} />
      <Bullets title="Not analysed" items={coverage.not_analysed} />
      <Bullets title="Notes" items={coverage.notes} />
      <Bullets title="Limitations" items={limitations} />
      <div>
        <h3 className="mb-1 text-sm font-medium">AI reasoning</h3>
        <p className="text-sm text-muted-foreground">{aiText(ai)}</p>
      </div>
    </section>
  );
}
