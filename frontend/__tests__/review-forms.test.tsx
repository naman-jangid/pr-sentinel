import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FindingReviewForm, OverrideVerdictForm } from "@/components/report/review-forms";
import type { CreateReviewResponse } from "@/types/api";
import { renderWithQuery } from "./test-utils";

// Test-only response, shaped like the backend contract.
const okResponse: CreateReviewResponse = {
  review: {
    review_id: "r1",
    finding_id: "F3",
    decision: "false_positive",
    new_verdict: null,
    reason: "Test fixture value",
    reviewer_label: null,
    original_classification: "unreviewed",
    updated_classification: "false_positive",
    created_at: "2026-12-12T00:00:00Z",
  },
  finding_status: "false_positive",
  risk_score: 10,
  final_verdict: "REVIEW_REQUIRED",
};

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => vi.unstubAllGlobals());

describe("FindingReviewForm", () => {
  it("requires a decision and a non-blank reason before calling the API", async () => {
    const fetchFn = mockFetch(201, okResponse);
    renderWithQuery(<FindingReviewForm analysisId="a1" token="rt_abc" findingId="F3" />);
    fireEvent.click(screen.getByRole("button", { name: "Submit decision" }));
    expect(await screen.findByText("Choose a decision.")).toBeInTheDocument();
    expect(screen.getByText("A reason is required.")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText(/False positive/));
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: "Submit decision" }));
    expect(await screen.findByText("A reason is required.")).toBeInTheDocument();
    expect(fetchFn).not.toHaveBeenCalled();
  });

  it("posts the decision with the review token header", async () => {
    const fetchFn = mockFetch(201, okResponse);
    const { client } = renderWithQuery(
      <FindingReviewForm analysisId="a1" token="rt_abc" findingId="F3" />,
    );
    const invalidate = vi.spyOn(client, "invalidateQueries");
    fireEvent.click(screen.getByLabelText(/False positive/));
    fireEvent.change(screen.getByLabelText("Reason (required)"), {
      target: { value: "  Test value only  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit decision" }));

    await waitFor(() => expect(fetchFn).toHaveBeenCalledTimes(1));
    const [url, init] = fetchFn.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/analyses/a1/reviews");
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["X-Review-Token"]).toBe("rt_abc");
    expect(JSON.parse(init.body as string)).toEqual({
      target: { type: "finding", finding_id: "F3" },
      decision: "false_positive",
      reason: "Test value only",
      new_verdict: null,
      reviewer_label: null,
    });
    expect(await screen.findByText(/Decision recorded/)).toBeInTheDocument();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["report", "a1"] });
  });

  it("shows a rejected token inline", async () => {
    mockFetch(401, { title: "Invalid or missing review token", status: 401, code: "invalid_review_token" });
    renderWithQuery(<FindingReviewForm analysisId="a1" token="rt_bad" findingId="F3" />);
    fireEvent.click(screen.getByLabelText(/Confirm/));
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "Reason" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit decision" }));
    expect(await screen.findByText(/review token was rejected/)).toBeInTheDocument();
  });
});

describe("OverrideVerdictForm", () => {
  it("requires a verdict and reason, then posts an analysis-level override", async () => {
    const fetchFn = mockFetch(201, { ...okResponse, final_verdict: "HIGH_RISK" });
    renderWithQuery(<OverrideVerdictForm analysisId="a1" token="rt_abc" />);
    fireEvent.click(screen.getByRole("button", { name: "Record override" }));
    expect(await screen.findByText("Choose a verdict.")).toBeInTheDocument();
    expect(screen.getByText("A reason is required.")).toBeInTheDocument();
    expect(fetchFn).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("New verdict"), { target: { value: "HIGH_RISK" } });
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "Payments path" } });
    fireEvent.click(screen.getByRole("button", { name: "Record override" }));
    await waitFor(() => expect(fetchFn).toHaveBeenCalledTimes(1));
    const [, init] = fetchFn.mock.calls[0] as [string, RequestInit];
    expect((init.headers as Record<string, string>)["X-Review-Token"]).toBe("rt_abc");
    expect(JSON.parse(init.body as string)).toEqual({
      target: { type: "analysis" },
      decision: "override_verdict",
      reason: "Payments path",
      new_verdict: "HIGH_RISK",
      reviewer_label: null,
    });
  });

  it("shows analysis_not_completed inline", async () => {
    mockFetch(409, { title: "The analysis has not completed", status: 409, code: "analysis_not_completed" });
    renderWithQuery(<OverrideVerdictForm analysisId="a1" token="rt_abc" />);
    fireEvent.change(screen.getByLabelText("New verdict"), { target: { value: "BLOCK" } });
    fireEvent.change(screen.getByLabelText("Reason (required)"), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Record override" }));
    expect(await screen.findByText(/has not completed yet/)).toBeInTheDocument();
  });
});
