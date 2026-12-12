import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ReportView } from "@/components/report/report-view";
import { SAMPLE_REPORTS, sampleReport } from "./fixtures/report";
import { renderWithQuery } from "./test-utils";

describe("ReportView with real sample reports", () => {
  it.each(Object.keys(SAMPLE_REPORTS) as (keyof typeof SAMPLE_REPORTS)[])(
    "renders %s without HTML injection and with the synthetic disclosure",
    (key) => {
      const r = sampleReport(key);
      const { container } = renderWithQuery(<ReportView report={r} />);
      expect(screen.getByLabelText("Verdict")).toHaveAttribute("data-verdict", r.verdict.final);
      expect(screen.getByText(/Synthetic demo scenario/)).toBeInTheDocument();
      expect(container.querySelector("script")).toBeNull();
      expect(screen.getAllByText(/Read-only view/).length).toBeGreaterThan(0);
    },
  );

  it("opens the finding sheet from the ?finding= id and closes through the callback", async () => {
    const onSelect = vi.fn();
    renderWithQuery(
      <ReportView report={sampleReport("leaked-secret")} selectedFindingId="F1" onSelectFinding={onSelect} />,
    );
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Possible secret committed (aws-access-token)")).toBeInTheDocument();
    expect(within(dialog).getByText("REDACTED")).toBeInTheDocument();
    expect(within(dialog).getByText(/review token, which is kept only/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
    expect(onSelect).toHaveBeenCalledWith(null);
  });

  it("shows review decision buttons in the sheet when a token exists", async () => {
    renderWithQuery(
      <ReportView report={sampleReport("silent-breaker")} selectedFindingId="F1" reviewToken="rt_x" />,
    );
    const dialog = await screen.findByRole("dialog");
    for (const label of [/Confirm/, /False positive/, /Accept risk/, /Needs investigation/]) {
      expect(within(dialog).getByLabelText(label)).toBeInTheDocument();
    }
    // The modal sheet hides the page behind it from the accessibility tree.
    expect(screen.getByRole("button", { name: /Override verdict/, hidden: true })).toBeInTheDocument();
  });

  it("finding ids in triggers open the finding", () => {
    const onSelect = vi.fn();
    renderWithQuery(<ReportView report={sampleReport("silent-breaker")} onSelectFinding={onSelect} />);
    const why = screen.getByRole("heading", { name: "Why this verdict" }).closest("section") as HTMLElement;
    fireEvent.click(within(why).getAllByRole("button", { name: "Open finding F1" })[0]);
    expect(onSelect).toHaveBeenCalledWith("F1");
  });

  it("shows blast radius stale dependents", () => {
    renderWithQuery(<ReportView report={sampleReport("silent-breaker")} />);
    const blast = screen.getByRole("heading", { name: "Blast radius" }).closest("section") as HTMLElement;
    expect(within(blast).getByText("Stale dependents")).toBeInTheDocument();
    expect(within(blast).getAllByText("app/billing/invoice.py").length).toBeGreaterThan(0);
    expect(within(blast).getAllByText("sensitive: payments").length).toBeGreaterThan(0);
  });
});
