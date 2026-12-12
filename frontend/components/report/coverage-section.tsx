import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { Coverage } from "@/types/api";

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

const LEVEL_STYLE: Record<Coverage["level"], string> = {
  high: "bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-100",
  medium: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-100",
  low: "bg-orange-100 text-orange-900 dark:bg-orange-950 dark:text-orange-100",
};

export function CoverageSection({
  coverage,
  limitations,
}: {
  coverage: Coverage;
  limitations: string[];
}) {
  return (
    <section aria-labelledby="coverage-h" className="space-y-4 rounded-xl border bg-card p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="coverage-h" className="text-lg font-semibold">
          Coverage and limitations
        </h2>
        <Badge className={cn(LEVEL_STYLE[coverage.level])}>coverage {coverage.level}</Badge>
      </div>
      <Bullets title="Analysed" items={coverage.analysed} />
      <Bullets title="Not analysed" items={coverage.not_analysed} />
      <Bullets title="Notes" items={coverage.notes} />
      <Bullets title="Limitations" items={limitations} />
    </section>
  );
}
