"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

import { ExecutionList } from "@/components/executions/ExecutionList";
import { Button } from "@/components/ui/button";

export default function ExecutionsPage() {
  return (
    <div className="container py-8">
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight">
              Device Executions
            </h1>
            <p className="text-sm text-muted-foreground">
              Review per-device results and drill into run context.
            </p>
          </div>
          <Button asChild variant="outline" size="sm">
            <Link href="/executions/runs">
              View Runs
              <ArrowUpRight className="ml-2 h-4 w-4" />
            </Link>
          </Button>
        </div>
        <ExecutionList />
      </div>
    </div>
  );
}
