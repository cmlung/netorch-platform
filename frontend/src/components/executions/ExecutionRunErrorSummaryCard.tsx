"use client";

import type { ExecutionRunReasonBucket } from "@/types/execution-run";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

interface ExecutionRunErrorSummaryCardProps {
  buckets: ExecutionRunReasonBucket[];
  selectedReason?: string | null;
  onSelect: (bucket: ExecutionRunReasonBucket) => void;
  onClear: () => void;
}

export function ExecutionRunErrorSummaryCard({
  buckets,
  selectedReason,
  onSelect,
  onClear,
}: ExecutionRunErrorSummaryCardProps) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle className="text-lg font-semibold">Failure Reasons</CardTitle>
        {selectedReason ? (
          <Button variant="ghost" size="sm" onClick={onClear}>
            Clear Filter
          </Button>
        ) : null}
      </CardHeader>
      <CardContent className="space-y-3">
        {buckets.length === 0 ? (
          <div className="text-sm text-muted-foreground">
            No failure reasons recorded.
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {buckets.map((bucket) => (
              <Button
                key={`${bucket.reason_code}-${bucket.error_fingerprint}`}
                variant={
                  selectedReason === bucket.reason_code ? "default" : "secondary"
                }
                size="sm"
                onClick={() => onSelect(bucket)}
                className="gap-2"
              >
                <span>{bucket.reason_code}</span>
                <Badge variant="outline">{bucket.count}</Badge>
              </Button>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
