"use client";

import { use } from "react";
import { ExecutionRunDetail } from "@/components/executions/ExecutionRunDetail";

interface ExecutionRunDetailPageProps {
  params: Promise<{ id: string }>;
}

export default function ExecutionRunDetailPage({
  params,
}: ExecutionRunDetailPageProps) {
  const resolvedParams = use(params);

  return (
    <div className="container py-8">
      <ExecutionRunDetail runId={resolvedParams.id} />
    </div>
  );
}
