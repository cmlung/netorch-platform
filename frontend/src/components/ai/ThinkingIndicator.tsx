"use client";

import { cn } from "@/lib/utils";
import { Bot } from "lucide-react";

/**
 * @param compact — When true, renders without avatar and outer padding
 *   (for embedding inside AgentToolBlock which provides its own avatar).
 */
export function ThinkingIndicator({ compact = false }: { compact?: boolean }) {
  const dots = (
    <div className="flex items-center gap-1.5">
      <span className="text-sm text-muted-foreground">Thinking</span>
      <span className="flex items-center gap-0.5">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className={cn(
              "inline-block w-1.5 h-1.5 rounded-full bg-muted-foreground/60",
              "animate-thinking-dot",
              "motion-reduce:animate-none motion-reduce:opacity-70"
            )}
            style={{ animationDelay: `${i * 200}ms` }}
          />
        ))}
      </span>
    </div>
  );

  if (compact) {
    return (
      <div className="py-1 animate-in fade-in duration-300">
        <div className="rounded-2xl px-4 py-3 bg-muted/50 border inline-block">
          {dots}
        </div>
      </div>
    );
  }

  return (
    <div className="flex gap-3 py-4 px-4 animate-in fade-in duration-300">
      {/* Avatar — same style as ChatMessage assistant */}
      <div className="flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center bg-green-500/20 text-green-600 dark:text-green-500">
        <Bot className="w-4 h-4" />
      </div>

      {/* Thinking bubble */}
      <div className="flex-1 min-w-0 max-w-[80%]">
        <div className="rounded-2xl px-4 py-3 bg-muted/50 border inline-block">
          {dots}
        </div>
      </div>
    </div>
  );
}
