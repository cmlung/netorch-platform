"use client";

import { useQuery } from "@tanstack/react-query";
import { Sparkles, Loader2 } from "lucide-react";

import { executionRunsApi } from "@/lib/api/execution-runs";
import { Button } from "@/components/ui/button";

interface AIReviewButtonProps {
  runId: string;
  runStatus: string;
  deviceCount: number;
}

export function AIReviewButton({
  runId,
  runStatus,
  deviceCount,
}: AIReviewButtonProps) {
  const { data: existingReview, isLoading: isCheckingExisting } = useQuery({
    queryKey: ["ai-review", runId],
    queryFn: () => executionRunsApi.getAIReview(runId),
    enabled: ["completed", "failed"].includes(runStatus),
    staleTime: 30000,
  });

  const hasExistingReview = existingReview?.success && existingReview?.report;
  const canReview = ["completed", "failed"].includes(runStatus);

  const handleScrollToReview = () => {
    const section = document.getElementById("ai-review-section");
    if (section) {
      section.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  if (isCheckingExisting) {
    return (
      <Button variant="outline" disabled className="gap-2">
        <Loader2 className="h-4 w-4 animate-spin" />
        AI Review
      </Button>
    );
  }

  return (
    <Button
      variant="outline"
      onClick={handleScrollToReview}
      disabled={!canReview}
      className="gap-2"
    >
      <Sparkles className="h-4 w-4" />
      AI Review
      {hasExistingReview && (
        <span className="inline-flex h-2 w-2 rounded-full bg-emerald-500" />
      )}
      {deviceCount > 0 && (
        <span className="text-xs text-muted-foreground">({deviceCount})</span>
      )}
    </Button>
  );
}
