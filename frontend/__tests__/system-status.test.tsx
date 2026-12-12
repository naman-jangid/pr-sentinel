import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { SystemStatus } from "@/components/system-status";
import * as api from "@/services/api";
import type { ReadinessResponse } from "@/types/api";

vi.mock("@/services/api");

const ready: ReadinessResponse = {
  status: "degraded",
  version: "0.1.0",
  checks: {
    database: { status: "ok", detail: null },
    migrations: { status: "ok", current: "0001", head: "0001" },
    scanners: {
      semgrep: { status: "ok", version: "1.99.0" },
      gitleaks: { status: "ok", version: "8.24.2" },
      osv_scanner: { status: "ok", version: "2.0.1" },
      guarddog: { status: "missing", version: null },
    },
  },
};

function renderStatus() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <SystemStatus />
    </QueryClientProvider>,
  );
}

describe("SystemStatus", () => {
  beforeEach(() => vi.resetAllMocks());

  it("renders scanner versions and missing scanners", async () => {
    vi.mocked(api.getReadiness).mockResolvedValue(ready);
    renderStatus();
    expect(await screen.findByText("1.99.0")).toBeInTheDocument();
    expect(screen.getByText("8.24.2")).toBeInTheDocument();
    expect(screen.getByText("2.0.1")).toBeInTheDocument();
    expect(screen.getByText("degraded")).toBeInTheDocument();
    expect(screen.getByText("GuardDog")).toBeInTheDocument();
    expect(screen.getByText("missing")).toBeInTheDocument();
  });

  it("shows Backend unreachable on failure", async () => {
    vi.mocked(api.getReadiness).mockRejectedValue(new Error("network"));
    renderStatus();
    expect(await screen.findByText("Backend unreachable")).toBeInTheDocument();
  });
});
