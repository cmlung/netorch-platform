import { Minimize2, Zap } from "lucide-react";

import { cn } from "@/lib/utils";

import { Button } from "@/components/ui/button";

interface ContextWarningBannerProps {
  contextPercentage: number | null;
  contextWarningText: string;
  showCompressAction: boolean;
  isCompressDisabled: boolean;
  onCompress: () => void;
}

export function ContextWarningBanner({
  contextPercentage,
  contextWarningText,
  showCompressAction,
  isCompressDisabled,
  onCompress,
}: ContextWarningBannerProps) {
  if (contextPercentage === null || contextPercentage < 85) {
    return null;
  }

  const isCritical = contextPercentage >= 95;

  return (
    <div
      role={isCritical ? "alert" : "status"}
      aria-live={isCritical ? "assertive" : "polite"}
      className={cn(
        "mx-4 mb-2 px-4 py-2 rounded-lg flex items-center justify-between",
        isCritical
          ? "bg-destructive/10 border border-destructive/30 text-destructive"
          : "bg-orange-500/10 border border-orange-500/30 text-orange-600 dark:text-orange-400",
      )}
    >
      <div className="flex items-center gap-2 text-sm">
        <Zap className="w-4 h-4" />
        <span>{contextWarningText}</span>
      </div>
      {showCompressAction && (
        <Button
          variant="ghost"
          size="sm"
          onClick={onCompress}
          className="h-7 text-xs"
          disabled={isCompressDisabled}
        >
          <Minimize2 className="w-3 h-3 mr-1" />
          Compress
        </Button>
      )}
    </div>
  );
}
