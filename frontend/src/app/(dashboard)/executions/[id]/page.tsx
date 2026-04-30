"use client";

import { useParams } from "next/navigation";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";

import { executionsApi } from "@/lib/api/executions";
import { ExecutionDetail } from "@/components/executions/ExecutionDetail";
import { ExecutionStatusBadge } from "@/components/executions/ExecutionStatusBadge";

export default function ExecutionDetailPage() {
  const params = useParams();
  const executionId = params.id as string;

  const { data: execution } = useQuery({
    queryKey: ["execution", executionId],
    queryFn: () => executionsApi.get(executionId),
  });

  return (
    <div className="container py-8">
      <div className="mb-8">
        <Link
          href="/executions"
          className="inline-flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors mb-4"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Executions
        </Link>
        <div className="flex items-center gap-3">
          <h1 className="text-3xl font-bold">Execution Details</h1>
          {execution && <ExecutionStatusBadge execution={execution} />}
        </div>
        <p className="text-muted-foreground mt-2">
          Execution ID: {executionId}
        </p>
      </div>
      <ExecutionDetail executionId={executionId} />
    </div>
  );
}
