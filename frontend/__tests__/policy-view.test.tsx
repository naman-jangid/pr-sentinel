import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PolicyView } from "@/components/policy-view";
import * as api from "@/services/api";
import { renderWithQuery } from "./test-utils";

vi.mock("@/services/api", async (orig) => ({
  ...(await orig<typeof import("@/services/api")>()),
  getActivePolicy: vi.fn(),
}));

describe("PolicyView", () => {
  beforeEach(() => vi.resetAllMocks());

  it("renders weights, bands, rules, AI cap and hash read-only", async () => {
    vi.mocked(api.getActivePolicy).mockResolvedValue({
      hash: "sha256:test",
      policy: {
        name: "default",
        weights: {
          vulnerability_severity: 0.25,
          exploitability: 0.2,
          dependency_reputation: 0.2,
          code_change: 0.15,
          secret_exposure: 0.1,
          cicd_config: 0.1,
        },
        bands: { review_required: 20, high_risk: 50 },
        factors: { preexisting: 0.2, test_path_secret: 0.3 },
        blast_radius: { max_depth: 4, stale_dependents_high_risk: 3 },
        gates: { secret_introduced: true, known_malicious: false },
        floors: { supply_chain_corroborated: "HIGH_RISK", stale_dependents: true },
        ai: { mode: "auto", max_escalation: "REVIEW_REQUIRED" },
      },
    });
    renderWithQuery(<PolicyView />);
    expect(await screen.findByText("sha256:test")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.getByText("raises to High risk")).toBeInTheDocument();
    expect(screen.getByText("disabled")).toBeInTheDocument();
    expect(screen.getAllByText("Review required").length).toBeGreaterThan(0);
    expect(screen.queryByRole("textbox")).toBeNull();
  });
});
