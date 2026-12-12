"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createReview } from "@/services/api";
import type { CreateReviewRequest, CreateReviewResponse } from "@/types/api";

/** Submits a review decision and refreshes the report (the backend re-scores). */
export function useSubmitReview(analysisId: string, token: string) {
  const client = useQueryClient();
  return useMutation<CreateReviewResponse, Error, CreateReviewRequest>({
    mutationFn: (body) => createReview(analysisId, token, body),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["report", analysisId] }),
        client.invalidateQueries({ queryKey: ["analysis", analysisId] }),
      ]);
    },
  });
}
