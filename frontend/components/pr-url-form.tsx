"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { readAIMode } from "@/lib/ai-mode";
import { errorMessage } from "@/lib/errors";
import { prUrlSchema, type PrUrlValues } from "@/lib/pr-url";
import { storeReviewToken } from "@/lib/review-token";
import { createAnalysis } from "@/services/api";

export function PrUrlForm() {
  const router = useRouter();
  const [submitError, setSubmitError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<PrUrlValues>({ resolver: zodResolver(prUrlSchema), defaultValues: { prUrl: "" } });

  const onSubmit = handleSubmit(async ({ prUrl }) => {
    setSubmitError(null);
    try {
      const res = await createAnalysis(prUrl, readAIMode());
      storeReviewToken(res.analysis_id, res.review_token);
      router.push(`/analyses/${res.analysis_id}`);
    } catch (err) {
      setSubmitError(errorMessage(err));
    }
  });

  const message = errors.prUrl?.message ?? submitError;

  return (
    <form onSubmit={onSubmit} noValidate>
      <div className="flex flex-col gap-2 sm:flex-row">
        <Input
          type="url"
          aria-label="Pull request URL"
          aria-invalid={message ? true : undefined}
          placeholder="https://github.com/owner/repo/pull/123"
          className="h-10 bg-background sm:flex-1"
          {...register("prUrl")}
        />
        <Button type="submit" disabled={isSubmitting} className="h-10">
          {isSubmitting ? "Starting..." : "Analyze PR"}
        </Button>
      </div>
      {message ? (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {message}
        </p>
      ) : null}
    </form>
  );
}
