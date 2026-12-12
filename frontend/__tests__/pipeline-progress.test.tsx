import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PipelineProgress } from "@/components/analysis/pipeline-progress";
import { steps } from "./fixtures/report";

describe("PipelineProgress", () => {
  it("renders skipped step messages", () => {
    render(<PipelineProgress steps={steps} defaultOpen={false} />);
    expect(screen.getByText("Blast radius")).toBeInTheDocument();
    expect(screen.getByText("Not implemented yet")).toBeInTheDocument();
    expect(screen.getByText("skipped")).toBeInTheDocument();
    expect(screen.getByText("1.5 s")).toBeInTheDocument();
  });
});
