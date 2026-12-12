"use client";

import { useQuery } from "@tanstack/react-query";
import { getReadiness } from "@/services/api";

export function useReadiness() {
  return useQuery({
    queryKey: ["readiness"],
    queryFn: getReadiness,
    refetchInterval: 15_000,
    retry: false,
  });
}
