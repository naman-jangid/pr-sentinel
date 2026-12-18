import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AIModeSelect } from "@/components/ai-mode-select";
import { DemoScenarios } from "@/components/demo-scenarios";
import { readAIMode, resetAIModeForTests } from "@/lib/ai-mode";
import * as api from "@/services/api";

vi.mock("@/services/api");
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

beforeEach(() => {
  vi.restoreAllMocks();
  resetAIModeForTests();
  window.localStorage.clear();
  vi.mocked(api.listDemoScenarios).mockResolvedValue([
    { key: "trojan-horse", title: "Trojan horse", description: "Synthetic", simulated: [] },
  ]);
  vi.mocked(api.createDemoAnalysis).mockResolvedValue({
    analysis_id: "a1",
    review_token: "rt_x",
  } as Awaited<ReturnType<typeof api.createDemoAnalysis>>);
});

describe("AI mode", () => {
  it("defaults to auto and ignores unknown stored values", () => {
    window.localStorage.setItem("prs:ai-mode", "sometimes");
    expect(readAIMode()).toBe("auto");
    render(<AIModeSelect />);
    expect(screen.getByRole("radio", { name: "Auto" })).toBeChecked();
  });

  it("remembers the choice and sends it with a demo analysis", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <AIModeSelect />
        <DemoScenarios />
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("radio", { name: "Off" }));
    expect(screen.getByRole("radio", { name: "Off" })).toBeChecked();
    expect(screen.getByText(/no Gemini call/)).toBeInTheDocument();
    expect(readAIMode()).toBe("never");

    fireEvent.click(await screen.findByRole("button", { name: "Run demo" }));
    await waitFor(() =>
      expect(api.createDemoAnalysis).toHaveBeenCalledWith("trojan-horse", "never"),
    );
    expect(push).toHaveBeenCalledWith("/analyses/a1");
  });

  it("sends the chosen mode even when browser storage is blocked", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <AIModeSelect />
        <DemoScenarios />
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("radio", { name: "Off" }));
    expect(screen.getByRole("radio", { name: "Off" })).toBeChecked();
    expect(readAIMode()).toBe("never");

    fireEvent.click(await screen.findByRole("button", { name: "Run demo" }));
    await waitFor(() =>
      expect(api.createDemoAnalysis).toHaveBeenCalledWith("trojan-horse", "never"),
    );
  });
});
