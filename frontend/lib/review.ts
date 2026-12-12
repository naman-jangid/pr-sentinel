import { z } from "zod";
import { ApiError } from "@/services/api";
import { errorMessage } from "@/lib/errors";
import type { ReviewDecisionType } from "@/types/api";

export const FINDING_DECISIONS = [
  "confirm",
  "false_positive",
  "accept_risk",
  "needs_investigation",
] as const;

export type FindingDecision = (typeof FINDING_DECISIONS)[number];

export const DECISION_LABEL: Record<ReviewDecisionType, string> = {
  confirm: "Confirm",
  false_positive: "False positive",
  accept_risk: "Accept risk",
  needs_investigation: "Needs investigation",
  override_verdict: "Override verdict",
};

export const DECISION_HELP: Record<FindingDecision, string> = {
  confirm: "Real and relevant. No score change; badged human-confirmed.",
  false_positive: "Not a real issue. Excluded from score, gates and floors.",
  accept_risk: "Real but accepted. Still scored; no longer triggers gates or floors.",
  needs_investigation: "Unclear. No score change; flagged for follow-up.",
};

const reason = z
  .string()
  .trim()
  .min(1, "A reason is required.")
  .max(2000, "Keep the reason under 2000 characters.");

export const findingReviewSchema = z.object({
  decision: z.enum(FINDING_DECISIONS, { message: "Choose a decision." }),
  reason,
});
export type FindingReviewValues = z.infer<typeof findingReviewSchema>;

export const overrideSchema = z.object({
  new_verdict: z.enum(["LOW_RISK", "REVIEW_REQUIRED", "HIGH_RISK", "BLOCK"], {
    message: "Choose a verdict.",
  }),
  reason,
});
export type OverrideValues = z.infer<typeof overrideSchema>;

/** Inline, plain-text message for a failed review submission. */
export function reviewErrorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.code === "invalid_review_token" || err.status === 401) {
      return "The review token was rejected. Reviews need the token from the browser that started this analysis.";
    }
    if (err.code === "analysis_not_completed" || err.status === 409) {
      return "The analysis has not completed yet, so it cannot be reviewed.";
    }
    if (err.code === "finding_not_found") {
      return "This finding no longer exists in the analysis.";
    }
    if (err.status === 404) {
      return "The review endpoint or analysis was not found. The backend may need to be rebuilt.";
    }
  }
  return errorMessage(err);
}
