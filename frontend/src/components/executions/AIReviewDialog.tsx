"use client";

import { format } from "date-fns";
import {
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Copy,
  FileCode,
  Zap,
  Info,
} from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import type {
  AIReviewReport,
  AIReviewVerdict,
  DeviceResult,
  Recommendation,
  ChangesOverview,
  AIReviewSummary,
} from "@/types/ai-review";

interface AIReviewDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  report: AIReviewReport | null;
}

// Verdict 顏色配置
const verdictConfig: Record<
  AIReviewVerdict,
  {
    color: string;
    bgColor: string;
    borderColor: string;
    icon: typeof CheckCircle2;
    label: string;
  }
> = {
  PASS: {
    color: "text-emerald-500",
    bgColor: "bg-emerald-500/10",
    borderColor: "border-emerald-500/30",
    icon: CheckCircle2,
    label: "PASS",
  },
  PARTIAL: {
    color: "text-amber-500",
    bgColor: "bg-amber-500/10",
    borderColor: "border-amber-500/30",
    icon: AlertTriangle,
    label: "PARTIAL",
  },
  FAIL: {
    color: "text-red-500",
    bgColor: "bg-red-500/10",
    borderColor: "border-red-500/30",
    icon: XCircle,
    label: "FAIL",
  },
};

export function AIReviewDialog({
  open,
  onOpenChange,
  report,
}: AIReviewDialogProps) {
  if (!report) return null;

  const verdict = verdictConfig[report.summary.verdict];
  const VerdictIcon = verdict.icon;

  const handleCopy = () => {
    navigator.clipboard.writeText(JSON.stringify(report, null, 2));
    toast.success("Report copied to clipboard");
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-4xl max-h-[90vh] p-0 overflow-hidden">
        {/* Header */}
        <div className={cn("px-6 py-4 border-b", verdict.bgColor)}>
          <DialogHeader>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <VerdictIcon className={cn("h-8 w-8", verdict.color)} />
                <div>
                  <DialogTitle className="text-xl font-semibold">
                    AI Run Review
                  </DialogTitle>
                  <DialogDescription>
                    Automated configuration change analysis
                  </DialogDescription>
                </div>
              </div>

              <Badge
                variant="outline"
                className={cn(
                  "text-base px-3 py-1 font-mono font-bold",
                  verdict.color,
                  verdict.borderColor
                )}
              >
                {verdict.label}
              </Badge>
            </div>
          </DialogHeader>
        </div>

        <ScrollArea className="flex-1 max-h-[calc(90vh-180px)]">
          <div className="p-6 space-y-6">
            {/* Summary Stats */}
            <SummaryStats summary={report.summary} />

            {/* Script Analysis */}
            <ChangesAnalysis overview={report.changes_overview} />

            {/* Device Results */}
            <DeviceResultsSection results={report.device_results} />

            {/* Recommendations */}
            {report.recommendations.length > 0 && (
              <RecommendationsSection
                recommendations={report.recommendations}
              />
            )}
          </div>
        </ScrollArea>

        {/* Footer */}
        <div className="px-6 py-3 border-t bg-muted/30 flex items-center justify-between">
          <div className="text-xs text-muted-foreground font-mono">
            {format(new Date(report.metadata.generated_at), "PP p")} ·{" "}
            {report.metadata.tokens_used.toLocaleString()} tokens ·{" "}
            {report.metadata.review_duration_ms}ms
          </div>
          <Button variant="outline" size="sm" onClick={handleCopy}>
            <Copy className="h-4 w-4 mr-2" />
            Copy JSON
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

// Summary Stats Component
function SummaryStats({ summary }: { summary: AIReviewSummary }) {
  const stats = [
    {
      label: "Total",
      value: summary.total_devices,
      icon: FileCode,
      color: "text-foreground",
    },
    {
      label: "Successful",
      value: summary.successful,
      icon: CheckCircle2,
      color: "text-emerald-500",
    },
    {
      label: "Failed",
      value: summary.failed,
      icon: XCircle,
      color: "text-red-500",
    },
    {
      label: "Warnings",
      value: summary.warnings,
      icon: AlertTriangle,
      color: "text-amber-500",
    },
  ];

  return (
    <div className="grid grid-cols-4 gap-3">
      {stats.map((stat) => (
        <Card key={stat.label} className="p-3">
          <div className="flex items-center justify-between mb-1">
            <span className="text-xs font-medium text-muted-foreground">
              {stat.label}
            </span>
            <stat.icon className={cn("h-4 w-4", stat.color)} />
          </div>
          <div className={cn("text-2xl font-semibold tabular-nums", stat.color)}>
            {stat.value}
          </div>
        </Card>
      ))}
    </div>
  );
}

// Changes Analysis Component
function ChangesAnalysis({ overview }: { overview: ChangesOverview }) {
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <Zap className="h-4 w-4 text-primary" />
          Script Analysis
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <h4 className="text-sm font-medium text-foreground mb-1">Purpose</h4>
          <p className="text-sm text-muted-foreground">{overview.script_purpose}</p>
        </div>

        {overview.expected_changes.length > 0 && (
          <div>
            <h4 className="text-sm font-medium text-foreground mb-2">
              Expected Changes
            </h4>
            <div className="flex flex-wrap gap-1.5">
              {overview.expected_changes.map((change, i) => (
                <Badge key={i} variant="secondary" className="text-xs">
                  {change}
                </Badge>
              ))}
            </div>
          </div>
        )}

        {overview.common_patterns.length > 0 && (
          <div>
            <h4 className="text-sm font-medium text-emerald-500 mb-2">
              Common Patterns Observed
            </h4>
            <ul className="text-sm text-muted-foreground space-y-1">
              {overview.common_patterns.map((pattern, i) => (
                <li key={i} className="flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500 mt-0.5 shrink-0" />
                  {pattern}
                </li>
              ))}
            </ul>
          </div>
        )}

        {overview.unexpected_changes.length > 0 && (
          <div>
            <h4 className="text-sm font-medium text-amber-500 mb-2">
              Unexpected Changes
            </h4>
            <ul className="text-sm text-muted-foreground space-y-1">
              {overview.unexpected_changes.map((change, i) => (
                <li key={i} className="flex items-start gap-2">
                  <AlertTriangle className="h-4 w-4 text-amber-500 mt-0.5 shrink-0" />
                  {change}
                </li>
              ))}
            </ul>
          </div>
        )}

        {overview.ignored_patterns.length > 0 && (
          <div>
            <h4 className="text-sm font-medium text-muted-foreground mb-1">
              Ignored (Non-significant)
            </h4>
            <p className="text-xs text-muted-foreground">
              {overview.ignored_patterns.join(", ")}
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// Device Results Section
function DeviceResultsSection({
  results,
}: {
  results: AIReviewReport["device_results"];
}) {
  const sections = [
    {
      key: "failed" as const,
      label: "Failed Devices",
      color: "text-red-500",
    },
    {
      key: "warnings" as const,
      label: "Warnings",
      color: "text-amber-500",
    },
    {
      key: "successful" as const,
      label: "Successful Devices",
      color: "text-emerald-500",
    },
  ];

  const hasResults = sections.some((s) => results[s.key].length > 0);

  if (!hasResults) {
    return null;
  }

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Device Analysis</CardTitle>
      </CardHeader>
      <CardContent>
        <Accordion type="multiple" defaultValue={["failed", "warnings"]}>
          {sections.map(({ key, label, color }) => {
            const devices = results[key];
            if (devices.length === 0) return null;

            return (
              <AccordionItem key={key} value={key} className="border-none">
                <AccordionTrigger className="hover:no-underline py-2">
                  <div className="flex items-center gap-2">
                    <span className={cn("font-medium", color)}>{label}</span>
                    <Badge variant="outline" className={color}>
                      {devices.length}
                    </Badge>
                  </div>
                </AccordionTrigger>
                <AccordionContent>
                  <div className="space-y-2 pt-2">
                    {devices.map((device, i) => (
                      <DeviceResultCard key={i} device={device} />
                    ))}
                  </div>
                </AccordionContent>
              </AccordionItem>
            );
          })}
        </Accordion>
      </CardContent>
    </Card>
  );
}

// Single Device Result Card
function DeviceResultCard({ device }: { device: DeviceResult }) {
  const statusColors = {
    success: "border-l-emerald-500",
    failed: "border-l-red-500",
    warning: "border-l-amber-500",
  };

  return (
    <div
      className={cn(
        "p-3 rounded-md border border-l-4 bg-muted/30",
        statusColors[device.status]
      )}
    >
      <div className="flex items-start justify-between">
        <div>
          <div className="font-mono font-medium text-sm">{device.hostname}</div>
          <div className="text-xs text-muted-foreground">
            {device.ip_address} · {device.vendor || "Unknown vendor"}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {device.changes_validated ? (
            <Badge
              variant="outline"
              className="text-emerald-500 border-emerald-500/30 text-xs"
            >
              Validated
            </Badge>
          ) : (
            <Badge
              variant="outline"
              className="text-amber-500 border-amber-500/30 text-xs"
            >
              Needs Review
            </Badge>
          )}
        </div>
      </div>

      {device.diff_summary && (
        <div className="mt-2 text-xs text-muted-foreground bg-background p-2 rounded font-mono whitespace-pre-wrap">
          {device.diff_summary}
        </div>
      )}

      {(device.failure_reason || device.warning_reason) && (
        <div className="mt-2 text-xs text-red-400">
          {device.failure_reason || device.warning_reason}
        </div>
      )}

      {device.issues.length > 0 && (
        <div className="mt-2 space-y-1">
          {device.issues.map((issue, i) => (
            <div
              key={i}
              className="text-xs text-amber-400 flex items-start gap-1"
            >
              <AlertTriangle className="h-3 w-3 mt-0.5 shrink-0" />
              {issue}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// Recommendations Section
function RecommendationsSection({
  recommendations,
}: {
  recommendations: Recommendation[];
}) {
  const severityConfig = {
    critical: {
      color: "text-red-500",
      bgColor: "bg-red-500/10",
      borderColor: "border-red-500/30",
      icon: XCircle,
    },
    warning: {
      color: "text-amber-500",
      bgColor: "bg-amber-500/10",
      borderColor: "border-amber-500/30",
      icon: AlertTriangle,
    },
    info: {
      color: "text-blue-500",
      bgColor: "bg-blue-500/10",
      borderColor: "border-blue-500/30",
      icon: Info,
    },
  };

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Recommendations</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {recommendations.map((rec, i) => {
          const config = severityConfig[rec.severity];
          const Icon = config.icon;

          return (
            <div
              key={i}
              className={cn(
                "p-3 rounded-md border",
                config.bgColor,
                config.borderColor
              )}
            >
              <div className="flex items-start gap-3">
                <Icon className={cn("h-4 w-4 mt-0.5 shrink-0", config.color)} />
                <div className="flex-1">
                  <div className="flex items-center gap-2 mb-1">
                    <Badge
                      variant="outline"
                      className={cn("text-xs", config.color, config.borderColor)}
                    >
                      {rec.severity.toUpperCase()}
                    </Badge>
                    <span className="text-xs text-muted-foreground">
                      {rec.category}
                    </span>
                  </div>
                  <p className="text-sm">{rec.message}</p>
                  {rec.affected_devices.length > 0 && (
                    <p className="text-xs text-muted-foreground mt-1">
                      Affected: {rec.affected_devices.join(", ")}
                    </p>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}
