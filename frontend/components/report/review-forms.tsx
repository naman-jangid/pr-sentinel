"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useId } from "react";
import { useForm, type UseFormRegisterReturn } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useSubmitReview } from "@/hooks/use-submit-review";
import { VERDICT_LABEL, VERDICTS } from "@/lib/format";
import {
  DECISION_HELP,
  DECISION_LABEL,
  FINDING_DECISIONS,
  findingReviewSchema,
  overrideSchema,
  reviewErrorMessage,
  type FindingReviewValues,
  type OverrideValues,
} from "@/lib/review";
import { cn } from "@/lib/utils";

function ReasonField({
  id,
  error,
  registration,
}: {
  id: string;
  error: string | undefined;
  registration: UseFormRegisterReturn;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>Reason (required)</Label>
      <Textarea
        id={id}
        rows={3}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-err` : undefined}
        placeholder="Why? This is recorded in the review history."
        {...registration}
      />
      {error ? (
        <p id={`${id}-err`} role="alert" className="text-xs text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function FindingReviewForm({
  analysisId,
  token,
  findingId,
  onDone,
}: {
  analysisId: string;
  token: string;
  findingId: string;
  onDone?: () => void;
}) {
  const uid = useId();
  const mutation = useSubmitReview(analysisId, token);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<FindingReviewValues>({
    resolver: zodResolver(findingReviewSchema),
    defaultValues: { decision: undefined, reason: "" },
  });

  const onSubmit = handleSubmit(async (values) => {
    try {
      await mutation.mutateAsync({
        target: { type: "finding", finding_id: findingId },
        decision: values.decision,
        reason: values.reason,
        new_verdict: null,
        reviewer_label: null,
      });
      reset({ decision: undefined, reason: "" });
      onDone?.();
    } catch {
      // Shown inline from mutation.error below.
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-3" aria-label="Review this finding">
      <fieldset className="space-y-1.5">
        <legend className="mb-1 text-sm font-medium">Decision</legend>
        <div className="grid gap-1.5 sm:grid-cols-2">
          {FINDING_DECISIONS.map((d) => (
            <label
              key={d}
              className={cn(
                "flex cursor-pointer items-start gap-2 rounded-lg border p-2 text-sm has-checked:border-primary has-checked:bg-muted has-focus-visible:ring-2 has-focus-visible:ring-ring",
              )}
            >
              <input type="radio" value={d} className="mt-0.5" {...register("decision")} />
              <span>
                <span className="block font-medium">{DECISION_LABEL[d]}</span>
                <span className="block text-xs text-muted-foreground">{DECISION_HELP[d]}</span>
              </span>
            </label>
          ))}
        </div>
        {errors.decision?.message ? (
          <p role="alert" className="text-xs text-destructive">
            {errors.decision.message}
          </p>
        ) : null}
      </fieldset>
      <ReasonField id={`${uid}-reason`} error={errors.reason?.message} registration={register("reason")} />
      {mutation.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {reviewErrorMessage(mutation.error)}
        </p>
      ) : null}
      {mutation.isSuccess ? (
        <p role="status" className="text-sm text-muted-foreground">
          Decision recorded. The report was re-scored.
        </p>
      ) : null}
      <Button type="submit" disabled={mutation.isPending}>
        {mutation.isPending ? "Submitting..." : "Submit decision"}
      </Button>
    </form>
  );
}

export function OverrideVerdictForm({
  analysisId,
  token,
  onDone,
}: {
  analysisId: string;
  token: string;
  onDone?: () => void;
}) {
  const uid = useId();
  const mutation = useSubmitReview(analysisId, token);
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<OverrideValues>({
    resolver: zodResolver(overrideSchema),
    defaultValues: { new_verdict: undefined, reason: "" },
  });

  const onSubmit = handleSubmit(async (values) => {
    try {
      await mutation.mutateAsync({
        target: { type: "analysis" },
        decision: "override_verdict",
        reason: values.reason,
        new_verdict: values.new_verdict,
        reviewer_label: null,
      });
      onDone?.();
    } catch {
      // Shown inline from mutation.error below.
    }
  });

  const selectId = `${uid}-verdict`;
  return (
    <form
      onSubmit={onSubmit}
      noValidate
      aria-label="Override verdict"
      className="space-y-3 rounded-lg border bg-background p-3 text-foreground"
    >
      <p className="text-xs text-muted-foreground">
        A human override replaces the displayed final verdict. The deterministic and AI-adjusted
        verdicts stay visible, and the override is recorded with your reason.
      </p>
      <div className="space-y-1.5">
        <Label htmlFor={selectId}>New verdict</Label>
        <select
          id={selectId}
          className="h-8 w-full rounded-lg border border-input bg-transparent px-2 text-sm focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none sm:w-60"
          aria-invalid={errors.new_verdict ? true : undefined}
          defaultValue=""
          {...register("new_verdict")}
        >
          <option value="" disabled>
            Select a verdict
          </option>
          {VERDICTS.map((v) => (
            <option key={v} value={v}>
              {VERDICT_LABEL[v]}
            </option>
          ))}
        </select>
        {errors.new_verdict?.message ? (
          <p role="alert" className="text-xs text-destructive">
            {errors.new_verdict.message}
          </p>
        ) : null}
      </div>
      <ReasonField id={`${uid}-reason`} error={errors.reason?.message} registration={register("reason")} />
      {mutation.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {reviewErrorMessage(mutation.error)}
        </p>
      ) : null}
      <Button type="submit" disabled={mutation.isPending}>
        {mutation.isPending ? "Submitting..." : "Record override"}
      </Button>
    </form>
  );
}
