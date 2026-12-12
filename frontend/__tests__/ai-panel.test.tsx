import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AIPanel } from "@/components/report/ai-panel";
import type { AIResult, ValidatedInsight } from "@/types/api";

// Test-only AI output, not produced by a model.
function insight(id: string, status: ValidatedInsight["status"]): ValidatedInsight {
  return {
    id,
    type: "breaking_change",
    title: `Insight ${id}`,
    explanation: "Explanation",
    severity_suggestion: "medium",
    confidence: "medium",
    evidence: [{ finding_id: "F1", file_path: "app/x.py", line_start: 3, line_end: 3, quote: "x = 1", package: null }],
    reviewer_questions: ["Was this intended?"],
    status,
    rejection_reasons: status === "rejected" ? ["Quote does not match app/x.py:3"] : [],
    dropped_references: 0,
  };
}

const result: AIResult = {
  model: "gemini-test",
  prompt_version: "p1",
  pr_intent_summary: "Renames a field.",
  intent_alignment: "partially_aligned",
  insights: [insight("AI1", "validated"), insight("AI2", "rejected")],
  recommended_actions: ["Update the stale callers."],
  uncertainty_notes: ["Only import-level reachability."],
  rejected_claims: 2,
  escalated_to: "REVIEW_REQUIRED",
  escalation_insight_ids: ["AI1"],
  usage: { input: 1200, output: 300 },
  context_truncated: false,
};

describe("AIPanel", () => {
  it("explains a missing API key honestly", () => {
    render(<AIPanel ai={{ status: "skipped", skip_reason: "not_configured", error: null, result: null }} />);
    expect(
      screen.getByText(
        "AI reasoning is off: no Gemini API key configured. The verdict is fully deterministic.",
      ),
    ).toBeInTheDocument();
  });

  it("shows unknown skip reasons rather than hiding them", () => {
    render(<AIPanel ai={{ status: "skipped", skip_reason: "quota_exceeded", error: null, result: null }} />);
    expect(screen.getByText(/skipped \(quota exceeded\)/)).toBeInTheDocument();
  });

  it("shows the error when AI failed", () => {
    render(<AIPanel ai={{ status: "failed", skip_reason: null, error: "Gemini timed out", result: null }} />);
    expect(screen.getByText(/AI reasoning failed: Gemini timed out/)).toBeInTheDocument();
  });

  it("shows validated insights as AI hypotheses and hides rejected ones behind a toggle", () => {
    render(<AIPanel ai={{ status: "succeeded", skip_reason: null, error: null, result }} />);
    expect(screen.getByText("Renames a field.")).toBeInTheDocument();
    expect(screen.getByText("Insight AI1")).toBeInTheDocument();
    expect(screen.getAllByText("AI hypothesis").length).toBeGreaterThan(0);
    expect(screen.getByText("Was this intended?")).toBeInTheDocument();
    expect(
      screen.getByText("2 AI claims were discarded because their evidence could not be verified."),
    ).toBeInTheDocument();
    expect(screen.getByText(/raised the verdict to Review required/)).toBeInTheDocument();
    expect(screen.getByText(/model gemini-test/)).toHaveTextContent("tokens in 1200");

    expect(screen.queryByText("Insight AI2")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Show discarded claims \(1\)/ }));
    expect(screen.getByText("Insight AI2")).toBeInTheDocument();
    expect(screen.getByText("Quote does not match app/x.py:3")).toBeInTheDocument();
  });
});
