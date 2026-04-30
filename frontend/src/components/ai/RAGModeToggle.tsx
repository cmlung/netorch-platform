"use client";

import { useState, useEffect } from "react";
import { cn } from "@/lib/utils";
import { usePermissions } from "@/hooks/usePermissions";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { Zap, Layers, Info, Bot } from "lucide-react";

export type AIMode = "rag" | "full" | "agent";

interface RAGModeToggleProps {
  mode: AIMode;
  onModeChange: (mode: AIMode) => void;
  disabled?: boolean;
}

const MODE_INFO = {
  agent: {
    label: "Agent",
    description: "Agent Mode",
    tooltip: "AI automatically discovers and queries devices — no manual selection needed",
    icon: Bot,
    color: "text-violet-500",
    bgActive: "bg-violet-500/20",
    borderActive: "border-violet-500/50",
    glow: "shadow-violet-500/20",
  },
  rag: {
    label: "Smart",
    description: "RAG Mode",
    tooltip: "Intelligent retrieval - only loads relevant config sections (~5-10K tokens)",
    icon: Zap,
    color: "text-emerald-500",
    bgActive: "bg-emerald-500/20",
    borderActive: "border-emerald-500/50",
    glow: "shadow-emerald-500/20",
  },
  full: {
    label: "Full",
    description: "Complete Config",
    tooltip: "Loads entire device configurations (~50-100K tokens per 15 devices)",
    icon: Layers,
    color: "text-amber-500",
    bgActive: "bg-amber-500/20",
    borderActive: "border-amber-500/50",
    glow: "shadow-amber-500/20",
  },
};

const MODE_CYCLE: AIMode[] = ["agent", "rag", "full"];

export function RAGModeToggle({ mode, onModeChange, disabled }: RAGModeToggleProps) {
  const [isAnimating, setIsAnimating] = useState(false);
  const { can } = usePermissions();
  const canExecuteAgent = can("ai", "execute");

  // Filter MODE_CYCLE to exclude "agent" if user lacks ai:execute
  const availableModes: AIMode[] = canExecuteAgent
    ? MODE_CYCLE
    : MODE_CYCLE.filter((m) => m !== "agent");

  // Edge case: if current mode is "agent" but permission revoked, fall back to "rag"
  const effectiveMode = mode === "agent" && !canExecuteAgent ? "rag" : mode;

  useEffect(() => {
    if (mode === "agent" && !canExecuteAgent) {
      onModeChange("rag");
    }
  }, [mode, canExecuteAgent, onModeChange]);

  const handleToggle = () => {
    if (disabled) return;
    setIsAnimating(true);
    const idx = availableModes.indexOf(effectiveMode);
    const next = availableModes[(idx + 1) % availableModes.length];
    onModeChange(next);
  };

  useEffect(() => {
    if (isAnimating) {
      const timer = setTimeout(() => setIsAnimating(false), 300);
      return () => clearTimeout(timer);
    }
  }, [isAnimating]);

  const currentInfo = MODE_INFO[effectiveMode];
  const CurrentIcon = currentInfo.icon;

  return (
    <TooltipProvider delayDuration={200}>
      <div className="flex items-center gap-1.5">
        {/* Info tooltip */}
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              className="p-1 rounded-md text-muted-foreground/60 hover:text-muted-foreground transition-colors"
              onClick={(e) => e.preventDefault()}
            >
              <Info className="w-3.5 h-3.5" />
            </button>
          </TooltipTrigger>
          <TooltipContent side="bottom" className="max-w-[280px]">
            <div className="space-y-2 py-1">
              {canExecuteAgent && (
                <div className="flex items-center gap-2">
                  <Bot className="w-4 h-4 text-violet-500" />
                  <div>
                    <span className="font-medium">Agent Mode</span>
                    <p className="text-xs text-muted-foreground">
                      AI automatically discovers and queries devices.
                      No manual device selection needed.
                    </p>
                  </div>
                </div>
              )}
              <div className="flex items-center gap-2">
                <Zap className="w-4 h-4 text-emerald-500" />
                <div>
                  <span className="font-medium">Smart Mode</span>
                  <p className="text-xs text-muted-foreground">
                    Uses AI retrieval to load only relevant config sections.
                    Efficient for focused questions.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Layers className="w-4 h-4 text-amber-500" />
                <div>
                  <span className="font-medium">Full Mode</span>
                  <p className="text-xs text-muted-foreground">
                    Loads complete configurations. Better for broad analysis
                    but uses more context.
                  </p>
                </div>
              </div>
            </div>
          </TooltipContent>
        </Tooltip>

        {/* Toggle Button */}
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              onClick={handleToggle}
              disabled={disabled}
              className={cn(
                "relative flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg",
                "border transition-all duration-300 ease-out",
                "hover:scale-[1.02] active:scale-[0.98]",
                disabled && "opacity-50 cursor-not-allowed hover:scale-100",
                !disabled && "cursor-pointer",
                currentInfo.bgActive,
                currentInfo.borderActive,
                !disabled && `hover:shadow-lg ${currentInfo.glow}`
              )}
            >
              {/* Icon with animation */}
              <div
                className={cn(
                  "relative transition-transform duration-300",
                  isAnimating && "animate-pulse scale-110"
                )}
              >
                <CurrentIcon
                  className={cn(
                    "w-4 h-4 transition-all duration-300",
                    currentInfo.color,
                    isAnimating && "rotate-12"
                  )}
                />
                {/* Glow effect */}
                {!disabled && (
                  <div
                    className={cn(
                      "absolute inset-0 rounded-full blur-md opacity-50",
                      mode === "agent" ? "bg-violet-500" : mode === "rag" ? "bg-emerald-500" : "bg-amber-500"
                    )}
                  />
                )}
              </div>

              {/* Label */}
              <span
                className={cn(
                  "text-xs font-semibold tracking-wide uppercase transition-colors duration-300",
                  currentInfo.color
                )}
              >
                {currentInfo.label}
              </span>

              {/* Animated background pulse */}
              {isAnimating && (
                <div
                  className={cn(
                    "absolute inset-0 rounded-lg opacity-30 animate-ping",
                    mode === "agent" ? "bg-violet-500" : mode === "rag" ? "bg-emerald-500" : "bg-amber-500"
                  )}
                />
              )}
            </button>
          </TooltipTrigger>
          <TooltipContent side="bottom">
            <p className="text-xs">
              <span className="font-medium">{currentInfo.description}</span>
              <br />
              <span className="text-muted-foreground">{currentInfo.tooltip}</span>
            </p>
            <p className="text-[10px] text-muted-foreground mt-1">
              Click to switch mode
            </p>
          </TooltipContent>
        </Tooltip>
      </div>
    </TooltipProvider>
  );
}
