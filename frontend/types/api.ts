export type CheckStatus = "ok" | "error" | "missing" | "pending";

export type ScannerName = "semgrep" | "gitleaks" | "osv_scanner" | "guarddog";

export interface ReadinessResponse {
  status: "ok" | "degraded" | "unavailable";
  version: string;
  checks: {
    database: { status: "ok" | "error"; detail: string | null };
    migrations: {
      status: "ok" | "pending" | "error";
      current: string | null;
      head: string | null;
    };
    scanners: Record<
      ScannerName,
      { status: "ok" | "missing" | "error"; version: string | null }
    >;
  };
}
