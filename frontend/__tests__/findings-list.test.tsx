import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FindingNavProvider } from "@/components/report/finding-nav";
import { FindingsList, groupFindings, PRE_EXISTING_COLLAPSE_AT } from "@/components/report/findings-list";
import { makeFinding } from "./fixtures/report";

function f(n: number, over: Parameters<typeof makeFinding>[0] = {}) {
  return makeFinding({ id: `id-${n}`, display_id: `F${n}`, ...over });
}

describe("groupFindings", () => {
  it("splits active, pre-existing, dismissed and accepted, sorted by severity", () => {
    const g = groupFindings([
      f(1, { severity: "low" }),
      f(2, { severity: "critical" }),
      f(3, { introduced: "pre_existing" }),
      f(4, { review_status: "false_positive" }),
      f(5, { review_status: "accepted_risk", introduced: "pre_existing" }),
      f(6, { introduced: "unknown", review_status: "needs_investigation" }),
      f(7, { review_status: "confirmed" }),
    ]);
    expect(g.current.map((x) => x.display_id)).toEqual(["F2", "F6", "F7", "F1"]);
    expect(g.preExisting.map((x) => x.display_id)).toEqual(["F3"]);
    expect(g.dismissed.map((x) => x.display_id)).toEqual(["F4"]);
    expect(g.accepted.map((x) => x.display_id)).toEqual(["F5"]);
  });
});

describe("FindingsList", () => {
  it("keeps the four provenance types visually distinct", () => {
    const { container } = render(
      <FindingsList
        findings={[
          f(1, { provenance: "scanner" }),
          f(2, { provenance: "heuristic" }),
          f(3, { provenance: "ai_hypothesis", review_status: "confirmed" }),
        ]}
      />,
    );
    expect(container.querySelector('[data-provenance="scanner"]')).toHaveTextContent("Scanner");
    expect(container.querySelector('[data-provenance="heuristic"]')).toHaveTextContent("Heuristic");
    expect(container.querySelector('[data-provenance="ai_hypothesis"]')).toHaveTextContent(
      /AI hypothesis.*not scanner-verified/,
    );
    expect(container.querySelector('[data-provenance="human_confirmed"]')).toHaveTextContent(
      "Human-confirmed",
    );
  });

  it("collapses many pre-existing findings and keeps reviewed ones in their own groups", () => {
    const many = Array.from({ length: PRE_EXISTING_COLLAPSE_AT + 52 }, (_, i) =>
      f(100 + i, { introduced: "pre_existing", title: `Old advisory ${i}` }),
    );
    const { container } = render(
      <FindingsList
        findings={[
          f(1, { title: "New issue" }),
          f(2, { title: "Dismissed one", review_status: "false_positive" }),
          f(3, { title: "Accepted one", review_status: "accepted_risk" }),
          ...many,
        ]}
      />,
    );
    const details = Array.from(container.querySelectorAll("details"));
    const pre = details.find((d) => d.textContent?.startsWith("Pre-existing findings (57)"));
    const dismissed = details.find((d) => d.textContent?.startsWith("Dismissed (1)"));
    const accepted = details.find((d) => d.textContent?.startsWith("Accepted risks (1)"));
    expect(pre).toBeDefined();
    expect(pre?.open).toBe(false);
    expect(dismissed?.open).toBe(false);
    expect(within(dismissed as HTMLElement).getByText("Dismissed one")).toBeInTheDocument();
    expect(accepted?.open).toBe(false);
    expect(within(accepted as HTMLElement).getByText("Accepted one")).toBeInTheDocument();
  });

  it("opens few pre-existing findings by default", () => {
    const { container } = render(
      <FindingsList findings={[f(1, { introduced: "pre_existing" }), f(2, { introduced: "pre_existing" })]} />,
    );
    expect(container.querySelector("details")?.open).toBe(true);
  });

  it("opens the finding through the nav when a row is clicked", () => {
    const open = vi.fn();
    render(
      <FindingNavProvider value={{ known: new Set(["F1"]), open }}>
        <FindingsList findings={[f(1, { title: "Clickable" })]} />
      </FindingNavProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: /Clickable/ }));
    expect(open).toHaveBeenCalledWith("F1");
  });
});
