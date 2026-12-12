import { VERDICT_LABEL } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Verdict, VerdictView } from "@/types/api";

export const VERDICT_STYLE: Record<Verdict, string> = {
  BLOCK: "border-red-300 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-100",
  HIGH_RISK:
    "border-orange-300 bg-orange-50 text-orange-900 dark:border-orange-900 dark:bg-orange-950 dark:text-orange-100",
  REVIEW_REQUIRED:
    "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100",
  LOW_RISK:
    "border-slate-300 bg-slate-50 text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100",
};

export const VERDICT_BAR: Record<Verdict, string> = {
  BLOCK: "bg-red-600",
  HIGH_RISK: "bg-orange-500",
  REVIEW_REQUIRED: "bg-amber-500",
  LOW_RISK: "bg-slate-500",
};

export function VerdictBanner({ verdict }: { verdict: VerdictView }) {
  const extras: { label: string; value: Verdict }[] = [];
  if (verdict.deterministic !== verdict.final) {
    extras.push({ label: "Deterministic verdict", value: verdict.deterministic });
  }
  if (verdict.ai_adjusted) extras.push({ label: "AI-adjusted verdict", value: verdict.ai_adjusted });
  if (verdict.human_override) {
    extras.push({ label: "Human override", value: verdict.human_override });
  }

  return (
    <section
      aria-label="Verdict"
      data-verdict={verdict.final}
      className={cn("rounded-xl border p-5", VERDICT_STYLE[verdict.final])}
    >
      <p className="text-xs font-medium uppercase tracking-wide opacity-80">Verdict</p>
      <p className="text-3xl font-semibold tracking-tight">{VERDICT_LABEL[verdict.final]}</p>
      {verdict.final === "LOW_RISK" ? (
        <p className="mt-1 text-sm">No significant risks detected in the analysis performed.</p>
      ) : null}
      {extras.length > 0 ? (
        <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
          {extras.map((e) => (
            <li key={e.label}>
              <span className="opacity-80">{e.label}:</span>{" "}
              <span className="font-medium">{VERDICT_LABEL[e.value]}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
