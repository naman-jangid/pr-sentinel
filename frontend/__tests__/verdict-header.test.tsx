import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { scoreExplanation, VerdictHeader } from "@/components/report/verdict-header";
import { LOW_RISK_COPY } from "@/lib/format";
import type { ReportView } from "@/types/api";
import { makeReport, sampleReport } from "./fixtures/report";
import { renderWithQuery } from "./test-utils";

function header(r: ReportView, token: string | null = null) {
  return (
    <VerdictHeader
      verdict={r.verdict}
      assessment={r.assessment}
      humanOverride={r.human_override}
      analysisId={r.analysis.id}
      reviewToken={token}
    />
  );
}

describe("VerdictHeader", () => {
  it("LOW_RISK uses the required caveat and never says secure or safe", () => {
    const { container } = render(header(sampleReport("clean-refactor")));
    expect(screen.getByText("Low risk")).toBeInTheDocument();
    expect(container.textContent).toContain(LOW_RISK_COPY);
    expect(LOW_RISK_COPY).toBe("No significant risks detected within the analysis performed");
    expect(container.textContent?.toLowerCase()).not.toMatch(/secure|\bsafe\b/);
    expect(container.innerHTML).not.toMatch(/green|emerald/);
  });

  it("explains that a floor, not the score, decided the verdict", () => {
    const r = sampleReport("silent-breaker");
    render(header(r));
    expect(screen.getByLabelText("Verdict")).toHaveAttribute("data-verdict", "HIGH_RISK");
    expect(
      screen.getByText(
        "Score 10/100 (band Low risk): verdict raised to High risk by floor interface.stale_dependents.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Decided by the deterministic risk engine")).toBeInTheDocument();
    // Nothing differs, so no verdict trail.
    expect(screen.queryByRole("list", { name: "Verdict trail" })).toBeNull();
  });

  it("names the gate for a BLOCK verdict", () => {
    expect(scoreExplanation(sampleReport("leaked-secret").assessment)).toMatch(
      /verdict raised to Block by gate secret\.introduced/,
    );
  });

  it("says the verdict follows the band when no rule raised it", () => {
    expect(scoreExplanation(makeReport("LOW_RISK").assessment)).toMatch(/follows the score band/);
  });

  it("shows deterministic, AI-adjusted and human override separately with the reason", () => {
    const r = makeReport("HIGH_RISK");
    r.verdict = {
      final: "LOW_RISK",
      deterministic: "LOW_RISK",
      ai_adjusted: "REVIEW_REQUIRED",
      human_override: "LOW_RISK",
    };
    r.human_override = { verdict: "LOW_RISK", reason: "Fixture-only test helper, never shipped." };
    render(header(r));
    expect(screen.getByLabelText("Verdict")).toHaveAttribute("data-verdict", "LOW_RISK");
    expect(screen.getByText("Set by human override")).toBeInTheDocument();
    const trail = screen.getByRole("list", { name: "Verdict trail" });
    expect(trail).toHaveTextContent("Deterministic");
    expect(trail).toHaveTextContent("AI-adjusted");
    expect(trail).toHaveTextContent("Review required");
    expect(trail).toHaveTextContent("Human override");
    expect(trail).toHaveTextContent("Reason: Fixture-only test helper, never shipped.");
  });

  it("shows AI escalation as the source when only the AI changed the verdict", () => {
    const r = makeReport("REVIEW_REQUIRED");
    r.verdict = { final: "REVIEW_REQUIRED", deterministic: "LOW_RISK", ai_adjusted: "REVIEW_REQUIRED", human_override: null };
    render(header(r));
    expect(screen.getByText(/Escalated by validated AI reasoning/)).toBeInTheDocument();
  });

  it("offers Override verdict only with a review token", () => {
    const r = makeReport("REVIEW_REQUIRED");
    const { unmount } = render(header(r));
    expect(screen.queryByRole("button", { name: /Override verdict/ })).toBeNull();
    unmount();
    renderWithQuery(header(r, "rt_test"));
    expect(screen.getByRole("button", { name: /Override verdict/ })).toBeInTheDocument();
  });
});
