"use client";

import { useAIMode, writeAIMode } from "@/lib/ai-mode";
import type { AIMode } from "@/types/api";

const OPTIONS: { value: AIMode; label: string; hint: string }[] = [
  { value: "auto", label: "Auto", hint: "Gemini runs only when the PR has signals to reason about" },
  { value: "always", label: "Always", hint: "Gemini runs on every analysis (if configured)" },
  { value: "never", label: "Off", hint: "Deterministic engine only; no Gemini call" },
];

/** AI reasoning mode for new analyses. The verdict is deterministic in every mode. */
export function AIModeSelect() {
  const mode = useAIMode();
  const current = OPTIONS.find((o) => o.value === mode) ?? OPTIONS[0];

  return (
    <fieldset className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm">
      <legend className="sr-only">AI reasoning</legend>
      <span aria-hidden="true" className="font-medium">
        AI reasoning
      </span>
      <div className="inline-flex rounded-md border bg-background p-0.5">
        {OPTIONS.map((o) => (
          <label
            key={o.value}
            className="cursor-pointer rounded px-3 py-1 text-muted-foreground has-[:checked]:bg-secondary has-[:checked]:text-foreground has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring"
          >
            <input
              type="radio"
              name="ai-mode"
              value={o.value}
              checked={mode === o.value}
              onChange={() => writeAIMode(o.value)}
              className="sr-only"
            />
            {o.label}
          </label>
        ))}
      </div>
      <span className="text-muted-foreground">{current.hint}</span>
    </fieldset>
  );
}
