"use client";

import { useMemo } from "react";
import { cn } from "@/lib/utils";
import { AlertTriangle, Database } from "lucide-react";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

const STATUS_CONFIG = {
  unknown: {
    color: "text-muted-foreground",
    bgColor: "bg-muted-foreground/40",
    label: "Syncing",
  },
  normal: {
    color: "text-green-600 dark:text-green-500",
    bgColor: "bg-green-600 dark:bg-green-500",
    label: "Optimal",
  },
  elevated: {
    color: "text-yellow-600 dark:text-yellow-500",
    bgColor: "bg-yellow-600 dark:bg-yellow-500",
    label: "Elevated",
  },
  warning: {
    color: "text-orange-600 dark:text-orange-500",
    bgColor: "bg-orange-600 dark:bg-orange-500",
    label: "Warning",
  },
  critical: {
    color: "text-destructive",
    bgColor: "bg-destructive",
    label: "Critical",
  },
} as const;

// A small visible stub keeps the syncing state from looking empty while the
// real max token limit is still loading from the backend.
const SYNCING_PROGRESS_WIDTH = "18%";

function formatTokens(tokens: number) {
  if (tokens >= 1000000) return `${(tokens / 1000000).toFixed(1)}M`;
  if (tokens >= 1000) return `${(tokens / 1000).toFixed(1)}K`;
  return tokens.toString();
}

interface ContextGaugeProps {
  usedTokens: number;
  maxTokens: number | null;
  operationalLimit?: number | null;
  cachedTokens?: number;
  className?: string;
}

export function ContextGauge({
  usedTokens,
  maxTokens,
  operationalLimit,
  cachedTokens = 0,
  className,
}: ContextGaugeProps) {
  const hasKnownLimit = typeof maxTokens === "number" && maxTokens > 0;

  // Status is computed from operationalLimit (backend guard) when available,
  // otherwise falls back to maxTokens.  This lets the gauge show the model's
  // full context window (1M) while colouring thresholds relative to the
  // backend's operational guard (900K).
  const statusBasis =
    typeof operationalLimit === "number" && operationalLimit > 0
      ? operationalLimit
      : maxTokens;
  const hasKnownStatus = typeof statusBasis === "number" && statusBasis > 0;

  // Display percentage — drives progress bar width and "X%" label
  const accessiblePercentage = hasKnownLimit && maxTokens !== null
    ? Math.round(Math.min((usedTokens / maxTokens) * 100, 100))
    : undefined;

  const percentage = useMemo(() => {
    if (!hasKnownLimit || maxTokens === null) {
      return 0;
    }
    return Math.min((usedTokens / maxTokens) * 100, 100);
  }, [hasKnownLimit, maxTokens, usedTokens]);

  // Status percentage — drives colour thresholds (70/85/95%)
  const statusPercentage = useMemo(() => {
    if (!hasKnownStatus || statusBasis === null) {
      return 0;
    }
    return Math.min((usedTokens / statusBasis) * 100, 100);
  }, [hasKnownStatus, statusBasis, usedTokens]);

  const status = useMemo(() => {
    if (!hasKnownLimit) return "unknown" as const;
    if (statusPercentage >= 95) return "critical" as const;
    if (statusPercentage >= 85) return "warning" as const;
    if (statusPercentage >= 70) return "elevated" as const;
    return "normal" as const;
  }, [hasKnownLimit, statusPercentage]);

  const config = STATUS_CONFIG[status];

  return (
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger asChild>
          <div
            className={cn(
              "flex items-center gap-3 px-3 py-2 rounded-lg",
              "bg-muted/50 border",
              "cursor-help transition-colors",
              "hover:bg-muted",
              className
            )}
          >
            {/* Status Indicator */}
            <div className="relative flex items-center justify-center">
              <Database className={cn("w-4 h-4", config.color)} />
              {status === "critical" && (
                <AlertTriangle className="absolute -top-1 -right-1 w-3 h-3 text-destructive animate-pulse" />
              )}
            </div>

            {/* Gauge Bar */}
            <div className="flex-1 min-w-[100px]">
              <div className="flex items-center justify-between mb-1">
                <span className="text-[10px] font-medium text-muted-foreground uppercase tracking-wider">
                  Context
                </span>
                <span className={cn("text-[10px] font-medium", config.color)}>
                  {hasKnownLimit ? `${percentage.toFixed(0)}%` : "--"}
                </span>
              </div>
              <div
                className="relative h-1.5 bg-muted rounded-full overflow-hidden"
                role="progressbar"
                aria-label="Context window usage"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={accessiblePercentage}
                aria-valuetext={
                  hasKnownLimit && maxTokens !== null
                    ? `${usedTokens} of ${maxTokens} tokens used`
                    : "Context usage is syncing with backend"
                }
              >
                <div
                  className={cn(
                    "absolute inset-y-0 left-0 transition-all duration-500 rounded-full",
                    config.bgColor
                  )}
                  style={{ width: hasKnownLimit ? `${percentage}%` : SYNCING_PROGRESS_WIDTH }}
                />
              </div>
            </div>

            {/* Token Count */}
            <div className="text-right">
              <div className="text-xs font-medium">
                {formatTokens(usedTokens)}
              </div>
              <div className="text-[10px] text-muted-foreground">
                / {hasKnownLimit && maxTokens !== null ? formatTokens(maxTokens) : "syncing"}
              </div>
            </div>
          </div>
        </TooltipTrigger>
        <TooltipContent side="bottom" className="max-w-xs">
          <div className="space-y-2 text-xs">
            <div className="font-semibold">Context Window Usage</div>
            <div className="grid grid-cols-2 gap-2 text-muted-foreground">
              <span>Used:</span>
              <span className="font-mono">{usedTokens.toLocaleString()} tokens</span>
              <span>Max:</span>
              <span className="font-mono">
                {hasKnownLimit && maxTokens !== null
                  ? `${maxTokens.toLocaleString()} tokens`
                  : "Syncing with backend"}
              </span>
              {cachedTokens > 0 && (
                <>
                  <span>Cached:</span>
                  <span className="font-mono text-primary">{cachedTokens.toLocaleString()} tokens</span>
                </>
              )}
            </div>
            <div className="pt-2 border-t">
              <span className={config.color}>Status: {config.label}</span>
            </div>
          </div>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
