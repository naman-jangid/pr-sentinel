import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DependenciesPanel } from "@/components/report/dependencies-panel";
import { sampleReport } from "./fixtures/report";

describe("DependenciesPanel", () => {
  it("labels every simulated signal and fixture metadata as simulated", () => {
    const r = sampleReport("trojan-horse");
    const { container } = render(
      <DependenciesPanel changes={r.dependency_changes} packages={r.assessment.packages} />,
    );
    const signals = container.querySelectorAll('li[data-simulated="true"]');
    expect(signals).toHaveLength(5);
    signals.forEach((s) => expect(s).toHaveTextContent("Simulated (fixture)"));
    // 5 signals + the fixture metadata source.
    expect(screen.getAllByText("Simulated (fixture)")).toHaveLength(6);
    expect(screen.getByText("quickfmt-currency")).toBeInTheDocument();
    expect(screen.getByText("package risk 0.84")).toBeInTheDocument();
  });

  it("does not label live-registry signals as simulated", () => {
    const r = sampleReport("trojan-horse");
    const dep = r.dependency_changes[0];
    dep.metadata = dep.metadata ? { ...dep.metadata, source: "registry" } : null;
    dep.signals = dep.signals.map((s) => ({ ...s, simulated: false }));
    render(<DependenciesPanel changes={[dep]} packages={r.assessment.packages} />);
    expect(screen.queryByText("Simulated (fixture)")).toBeNull();
    expect(screen.getByText("Live registry")).toBeInTheDocument();
  });

  it("presents signals as signals, never as malware found", () => {
    const r = sampleReport("trojan-horse");
    const { container } = render(
      <DependenciesPanel changes={r.dependency_changes} packages={r.assessment.packages} />,
    );
    const text = container.textContent?.toLowerCase() ?? "";
    expect(text).toContain("signals to investigate");
    expect(text).not.toMatch(/malware (found|detected)|is malicious/);
  });
});
