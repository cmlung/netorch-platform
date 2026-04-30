"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, ExternalLink } from "lucide-react";

import { ExecutionFullDiff } from "@/components/executions/ExecutionFullDiff";
import { Button } from "@/components/ui/button";

export default function ExecutionFullDiffPage() {
  const params = useParams();
  const executionId = params.id as string;

  return (
    <div className="container py-8 space-y-6">
      <div className="space-y-3">
        <Button asChild variant="ghost" size="sm" className="w-fit">
          <Link href={`/executions/${executionId}`}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Execution Detail
          </Link>
        </Button>

        <div className="space-y-1">
          <h1 className="text-3xl font-bold">Full Diff Viewer</h1>
          <p className="text-sm text-muted-foreground">
            Execution ID: {executionId}
          </p>
          <Link
            href={`/executions/${executionId}`}
            className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
          >
            Open Execution Detail
            <ExternalLink className="h-3 w-3" />
          </Link>
        </div>
      </div>

      <ExecutionFullDiff executionId={executionId} />
    </div>
  );
}
