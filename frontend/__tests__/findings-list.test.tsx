import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FindingsList } from "@/components/report/findings-list";
import { makeFinding } from "./fixtures/report";

describe("FindingsList", () => {
  it("renders provenance badges", () => {
    render(
      <FindingsList
        findings={[
          makeFinding({ id: "1", display_id: "F1", provenance: "scanner" }),
          makeFinding({ id: "2", display_id: "F2", provenance: "heuristic" }),
          makeFinding({ id: "3", display_id: "F3", provenance: "ai_hypothesis", review_status: "confirmed" }),
        ]}
      />,
    );
    expect(screen.getByText("Scanner")).toBeInTheDocument();
    expect(screen.getByText("Heuristic")).toBeInTheDocument();
    expect(screen.getByText("AI hypothesis")).toBeInTheDocument();
    expect(screen.getByText(/not scanner-verified/)).toBeInTheDocument();
    expect(screen.getByText("Human-confirmed")).toBeInTheDocument();
  });

  it("renders evidence snippet as literal text, not HTML", () => {
    const { container } = render(<FindingsList findings={[makeFinding()]} />);
    const pre = container.querySelector("pre");
    expect(pre?.textContent).toBe("const x = '<script>alert(1)</script>';");
    expect(container.querySelector("script")).toBeNull();
  });
});
