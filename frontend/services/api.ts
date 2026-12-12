import type { ReadinessResponse } from "@/types/api";

export class ApiError extends Error {
  readonly kind: "unreachable" | "http" | "invalid";
  readonly status: number | null;

  constructor(
    kind: "unreachable" | "http" | "invalid",
    message: string,
    status: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
  }
}

function isReadinessResponse(value: unknown): value is ReadinessResponse {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.status === "string" &&
    typeof v.version === "string" &&
    typeof v.checks === "object" &&
    v.checks !== null
  );
}

/** GET /api/v1/health/ready. 200 and 503 both carry a ReadinessResponse body. */
export async function getReadiness(): Promise<ReadinessResponse> {
  let res: Response;
  try {
    res = await fetch("/api/v1/health/ready", {
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
  } catch {
    throw new ApiError("unreachable", "Backend unreachable");
  }

  if (res.status !== 200 && res.status !== 503) {
    throw new ApiError("http", `Unexpected response (HTTP ${res.status})`, res.status);
  }

  let body: unknown;
  try {
    body = await res.json();
  } catch {
    throw new ApiError("invalid", "Invalid readiness response", res.status);
  }
  if (!isReadinessResponse(body)) {
    throw new ApiError("invalid", "Invalid readiness response", res.status);
  }
  return body;
}
