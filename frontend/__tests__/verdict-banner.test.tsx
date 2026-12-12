import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { VerdictBanner } from "@/components/report/verdict-banner";
import type { Verdict } from "@/types/api";

const labels: [Verdict, string][] = [
  ["BLOCK", "Block"],
  ["HIGH_RISK", "High risk"],
  ["REVIEW_REQUIRED", "Review required"],
  ["LOW_RISK", "Low risk"],
];

describe("VerdictBanner", () => {
  it.each(labels)("renders %s", (v, label) => {
    render(<VerdictBanner verdict={{ final: v, deterministic: v, ai_adjusted: null, human_override: null }} />);
    expect(screen.getByText(label)).toBeInTheDocument();
    expect(screen.getByLabelText("Verdict")).toHaveAttribute("data-verdict", v);
  });

  it("LOW_RISK carries the caveat and never says secure or safe", () => {
    const { container } = render(
      <VerdictBanner verdict={{ final: "LOW_RISK", deterministic: "LOW_RISK", ai_adjusted: null, human_override: null }} />,
    );
    expect(
      screen.getByText("No significant risks detected in the analysis performed."),
    ).toBeInTheDocument();
    expect(container.textContent?.toLowerCase()).not.toMatch(/secure|\bsafe\b/);
    expect(container.innerHTML).not.toMatch(/green|emerald/);
  });

  it("labels deterministic, AI and human verdicts when they differ", () => {
    render(
      <VerdictBanner
        verdict={{ final: "BLOCK", deterministic: "HIGH_RISK", ai_adjusted: "REVIEW_REQUIRED", human_override: "BLOCK" }}
      />,
    );
    expect(screen.getByText("Deterministic verdict:")).toBeInTheDocument();
    expect(screen.getByText("AI-adjusted verdict:")).toBeInTheDocument();
    expect(screen.getByText("Human override:")).toBeInTheDocument();
  });
});
