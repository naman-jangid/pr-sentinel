import type {
  ActivePolicyResponse,
  AnalysisListItem,
  AnalysisOptions,
  AnalysisView,
  CreateAnalysisRequest,
  CreateAnalysisResponse,
  CreateDemoAnalysisRequest,
  CreateReviewRequest,
  CreateReviewResponse,
  DemoScenarioView,
  ProblemDetails,
  ReadinessResponse,
  ReportView,
} from "@/types/api";

export type ApiErrorKind = "unreachable" | "http" | "invalid";

export interface ApiErrorInit {
  kind: ApiErrorKind;
  status?: number | null;
  code?: string | null;
  title?: string | null;
  detail?: string | null;
  retryAfter?: number | null;
}

/** Error from the API: transport failure, problem+json response, or malformed body. */
export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status: number | null;
  readonly code: string | null;
  readonly title: string | null;
  readonly detail: string | null;
  /** Seconds, from the Retry-After header (429). */
  readonly retryAfter: number | null;

  constructor(message: string, init: ApiErrorInit) {
    super(message);
    this.name = "ApiError";
    this.kind = init.kind;
    this.status = init.status ?? null;
    this.code = init.code ?? null;
    this.title = init.title ?? null;
    this.detail = init.detail ?? null;
    this.retryAfter = init.retryAfter ?? null;
  }
}

const BASE = "/api/v1";

async function toApiError(res: Response): Promise<ApiError> {
  let problem: ProblemDetails = {};
  try {
    const body: unknown = await res.json();
    if (typeof body === "object" && body !== null) problem = body as ProblemDetails;
  } catch {
    // Non-JSON error body: fall back to the status line below.
  }
  const retryHeader = res.headers.get("Retry-After");
  const retry = retryHeader !== null ? Number.parseInt(retryHeader, 10) : NaN;
  const title = typeof problem.title === "string" ? problem.title : `HTTP ${res.status}`;
  return new ApiError(title, {
    kind: "http",
    status: res.status,
    code: typeof problem.code === "string" ? problem.code : null,
    title,
    detail: typeof problem.detail === "string" ? problem.detail : null,
    retryAfter: Number.isFinite(retry) ? retry : null,
  });
}

async function request<T>(
  path: string,
  init?: { method?: "GET" | "POST"; body?: unknown; headers?: Record<string, string> },
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      method: init?.method ?? "GET",
      headers: {
        Accept: "application/json",
        ...(init?.body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
      body: init?.body !== undefined ? JSON.stringify(init.body) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Backend unreachable", { kind: "unreachable" });
  }
  if (!res.ok) throw await toApiError(res);
  try {
    return (await res.json()) as T;
  } catch {
    throw new ApiError("Invalid response from server", { kind: "invalid", status: res.status });
  }
}

const DEFAULT_OPTIONS: AnalysisOptions = { ai_mode: "auto" };

export function createAnalysis(prUrl: string): Promise<CreateAnalysisResponse> {
  const body: CreateAnalysisRequest = { pr_url: prUrl, options: DEFAULT_OPTIONS };
  return request("/analyses", { method: "POST", body });
}

export function listDemoScenarios(): Promise<DemoScenarioView[]> {
  return request("/demo/scenarios");
}

export function createDemoAnalysis(key: string): Promise<CreateAnalysisResponse> {
  const body: CreateDemoAnalysisRequest = { options: DEFAULT_OPTIONS };
  return request(`/demo/scenarios/${encodeURIComponent(key)}/analyses`, {
    method: "POST",
    body,
  });
}

export function getAnalysis(id: string): Promise<AnalysisView> {
  return request(`/analyses/${encodeURIComponent(id)}`);
}

export function getReport(id: string): Promise<ReportView> {
  return request(`/analyses/${encodeURIComponent(id)}/report`);
}

/**
 * POST /analyses/{id}/reviews. The review token is the capability returned when the
 * analysis was created; it is sent only in the X-Review-Token header, never in the URL.
 */
export function createReview(
  analysisId: string,
  token: string,
  body: CreateReviewRequest,
): Promise<CreateReviewResponse> {
  return request(`/analyses/${encodeURIComponent(analysisId)}/reviews`, {
    method: "POST",
    body,
    headers: { "X-Review-Token": token },
  });
}

export function getActivePolicy(): Promise<ActivePolicyResponse> {
  return request("/policies/active");
}

/** Listing may be disabled server-side (404); that is reported as "no list" (null). */
export async function listAnalyses(limit = 10): Promise<AnalysisListItem[] | null> {
  try {
    return await request<AnalysisListItem[]>(`/analyses?limit=${limit}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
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
    throw new ApiError("Backend unreachable", { kind: "unreachable" });
  }

  if (res.status !== 200 && res.status !== 503) {
    throw new ApiError(`Unexpected response (HTTP ${res.status})`, {
      kind: "http",
      status: res.status,
    });
  }

  let body: unknown;
  try {
    body = await res.json();
  } catch {
    throw new ApiError("Invalid readiness response", { kind: "invalid", status: res.status });
  }
  if (!isReadinessResponse(body)) {
    throw new ApiError("Invalid readiness response", { kind: "invalid", status: res.status });
  }
  return body;
}
