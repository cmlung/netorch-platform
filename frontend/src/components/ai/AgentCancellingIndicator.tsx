import { Loader2 } from "lucide-react";

export function AgentCancellingIndicator() {
  return (
    <div
      data-testid="agent-cancelling-indicator"
      role="status"
      aria-live="polite"
      className="flex gap-3 py-4 px-4 animate-in fade-in duration-300"
    >
      <div className="flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center bg-amber-500/15 text-amber-600 dark:text-amber-400">
        <Loader2 className="w-4 h-4 animate-spin" />
      </div>
      <div className="flex-1 min-w-0 max-w-[80%]">
        <div className="rounded-2xl px-4 py-3 bg-muted/50 border inline-flex items-center gap-2">
          <span className="text-sm text-foreground">Cancelling agent execution...</span>
        </div>
      </div>
    </div>
  );
}
