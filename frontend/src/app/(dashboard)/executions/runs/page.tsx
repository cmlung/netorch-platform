"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import { ExecutionRunList } from "@/components/executions/ExecutionRunList";
import { Button } from "@/components/ui/button";

export default function ExecutionRunsPage() {
  return (
    <div className="container py-8">
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-3xl font-semibold tracking-tight">Runs</h1>
            <p className="text-sm text-muted-foreground">
              Monitor batch runs and drill into device progress.
            </p>
          </div>
          <Button asChild variant="ghost" size="sm">
            <Link href="/executions">
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Device Executions
            </Link>
          </Button>
        </div>
        <ExecutionRunList />
      </div>
    </div>
  );
}
