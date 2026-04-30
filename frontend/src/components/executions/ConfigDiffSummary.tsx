"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ChevronDown,
  ChevronUp,
  GitCompare,
  Loader2,
  Minus,
  Plus,
} from "lucide-react";

import { configsApi } from "@/lib/api/configs";
import { cn } from "@/lib/utils";

interface ConfigDiffSummaryProps {
  preConfigId: string;
  postConfigId: string;
}

interface DiffHunk {
  id: number;
  type: "added" | "removed";
  lineStart: number;
  lineEnd: number;
  lines: string[];
}

interface DiffStats {
  added: number;
  removed: number;
  hunks: number;
}

function parseUnifiedDiff(diffContent: string): { hunks: DiffHunk[]; stats: DiffStats } {
  const lines = diffContent.split("\n");
  const hunks: DiffHunk[] = [];

  let added = 0;
  let removed = 0;
  let oldLine = 0;
  let newLine = 0;
  let activeHunk: DiffHunk | null = null;

  const flushHunk = () => {
    if (!activeHunk) return;
    activeHunk.id = hunks.length;
    hunks.push(activeHunk);
    activeHunk = null;
  };

  for (const line of lines) {
    if (line.startsWith("@@")) {
      flushHunk();
      const match = line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/);
      if (match) {
        oldLine = Number(match[1]);
        newLine = Number(match[2]);
      }
      continue;
    }

    if (line.startsWith("---") || line.startsWith("+++")) {
      continue;
    }

    if (line.startsWith("\\ No newline")) {
      continue;
    }

    if (line.startsWith("+")) {
      added += 1;
      if (!activeHunk || activeHunk.type !== "added") {
        flushHunk();
        activeHunk = {
          id: 0,
          type: "added",
          lineStart: newLine,
          lineEnd: newLine,
          lines: [],
        };
      } else {
        activeHunk.lineEnd = newLine;
      }
      activeHunk.lines.push(line.slice(1));
      newLine += 1;
      continue;
    }

    if (line.startsWith("-")) {
      removed += 1;
      if (!activeHunk || activeHunk.type !== "removed") {
        flushHunk();
        activeHunk = {
          id: 0,
          type: "removed",
          lineStart: oldLine,
          lineEnd: oldLine,
          lines: [],
        };
      } else {
        activeHunk.lineEnd = oldLine;
      }
      activeHunk.lines.push(line.slice(1));
      oldLine += 1;
      continue;
    }

    flushHunk();
    if (line.startsWith(" ")) {
      oldLine += 1;
      newLine += 1;
    }
  }

  flushHunk();

  return {
    hunks,
    stats: {
      added,
      removed,
      hunks: hunks.length,
    },
  };
}

export function ConfigDiffSummary({
  preConfigId,
  postConfigId,
}: ConfigDiffSummaryProps) {
  const [isExpanded, setIsExpanded] = useState(true);

  const {
    data: diffResult,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["config-diff", preConfigId, postConfigId],
    queryFn: () => configsApi.getDiff(preConfigId, postConfigId),
    enabled: !!preConfigId && !!postConfigId,
  });

  const { hunks, stats } = useMemo(() => {
    if (!diffResult?.diff_content) {
      return { hunks: [], stats: { added: 0, removed: 0, hunks: 0 } };
    }
    return parseUnifiedDiff(diffResult.diff_content);
  }, [diffResult?.diff_content]);

  const noChanges = stats.hunks === 0;

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 py-3 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" />
        <span>Loading diff...</span>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="text-sm text-muted-foreground py-2">
        Unable to load config diff
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Stats Bar */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className={cn(
          "w-full flex items-center justify-between p-3 rounded-lg",
          "bg-muted/50 hover:bg-muted transition-colors",
          "border border-border/50"
        )}
      >
        <div className="flex items-center gap-2.5">
          <GitCompare className="h-4 w-4 text-muted-foreground" />
          <span className="text-sm font-medium">Config Changes</span>
        </div>

        <div className="flex items-center gap-2">
          {/* Stats Pills */}
          {!noChanges ? (
            <>
              {stats.added > 0 && (
                <span className="flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
                  <Plus className="h-3 w-3" />
                  {stats.added}
                </span>
              )}
              {stats.removed > 0 && (
                <span className="flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-rose-500/10 text-rose-600 dark:text-rose-400">
                  <Minus className="h-3 w-3" />
                  {stats.removed}
                </span>
              )}
            </>
          ) : (
            <span className="text-xs text-muted-foreground">No changes</span>
          )}
          {isExpanded ? (
            <ChevronUp className="h-4 w-4 text-muted-foreground" />
          ) : (
            <ChevronDown className="h-4 w-4 text-muted-foreground" />
          )}
        </div>
      </button>

      {/* Expanded Content */}
      {isExpanded && (
        <div className="space-y-2">
          {noChanges ? (
            <div className="text-center py-4 text-sm text-muted-foreground">
              Configurations are identical
            </div>
          ) : (
            <>
              {/* Compact Hunk List */}
              <div className="space-y-1.5 max-h-64 overflow-y-auto">
                {hunks.slice(0, 10).map((hunk) => (
                  <CompactHunkCard key={hunk.id} hunk={hunk} />
                ))}
                {hunks.length > 10 && (
                  <div className="text-xs text-muted-foreground text-center py-2">
                    +{hunks.length - 10} more changes
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

function CompactHunkCard({ hunk }: { hunk: DiffHunk }) {
  const lineRange =
    hunk.lineStart === hunk.lineEnd
      ? `L${hunk.lineStart}`
      : `L${hunk.lineStart}-${hunk.lineEnd}`;

  const previewLines = hunk.lines.slice(0, 3);
  const hasMore = hunk.lines.length > 3;

  return (
    <div
      className={cn(
        "rounded-md border overflow-hidden",
        hunk.type === "added" && "border-emerald-500/30",
        hunk.type === "removed" && "border-rose-500/30"
      )}
    >
      {/* Hunk Header */}
      <div
        className={cn(
          "flex items-center justify-between px-2.5 py-1.5 text-xs",
          hunk.type === "added" &&
            "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400",
          hunk.type === "removed" &&
            "bg-rose-500/10 text-rose-700 dark:text-rose-400"
        )}
      >
        <div className="flex items-center gap-1.5">
          {hunk.type === "added" ? (
            <Plus className="h-3 w-3" />
          ) : (
            <Minus className="h-3 w-3" />
          )}
          <span className="font-medium uppercase">
            {hunk.type === "added" ? "Added" : "Removed"}
          </span>
        </div>
        <span className="font-mono opacity-70">{lineRange}</span>
      </div>

      {/* Preview Lines */}
      <div
        className={cn(
          "px-2 py-1.5 font-mono text-xs leading-relaxed",
          hunk.type === "added" && "bg-emerald-500/5",
          hunk.type === "removed" && "bg-rose-500/5"
        )}
      >
        {previewLines.map((line, idx) => (
          <div
            key={idx}
            className={cn(
              "truncate px-1 -mx-1 rounded transition-colors duration-150",
              "hover:bg-black/5 dark:hover:bg-white/10",
              hunk.type === "added" && "text-emerald-800 dark:text-emerald-300",
              hunk.type === "removed" && "text-rose-800 dark:text-rose-300"
            )}
          >
            {hunk.type === "added" ? "+" : "-"} {line || " "}
          </div>
        ))}
        {hasMore && (
          <div className="text-muted-foreground/60 mt-1">
            ...{hunk.lines.length - 3} more lines
          </div>
        )}
      </div>
    </div>
  );
}

export default ConfigDiffSummary;
