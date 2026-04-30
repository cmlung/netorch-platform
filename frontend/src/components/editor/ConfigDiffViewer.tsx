"use client";

import React, { useState, useMemo, useCallback, useEffect, useRef } from "react";
import { DiffEditor } from "@monaco-editor/react";
import { useTheme } from "next-themes";
import { cn } from "@/lib/utils";
import {
  ChevronDown,
  ChevronUp,
  Copy,
  Check,
  Columns2,
  GitCompare,
  Plus,
  Minus,
  Eye,
  EyeOff,
  ArrowUp,
  ArrowDown,
  FileText,
  Keyboard,
} from "lucide-react";

// ============================================================================
// Types
// ============================================================================

interface DiffHunk {
  id: number;
  originalStart: number;
  originalEnd: number;
  modifiedStart: number;
  modifiedEnd: number;
  originalLines: string[];
  modifiedLines: string[];
  contextBefore: string[];
  contextAfter: string[];
  type: "added" | "removed" | "modified";
}

export interface ConfigDiffViewerProps {
  original: string;
  modified: string;
  originalTitle?: string;
  modifiedTitle?: string;
  language?: string;
  className?: string;
  defaultExpanded?: boolean;
}

// ============================================================================
// Diff Parser - Extract change hunks with context
// ============================================================================

function parseDiffHunks(
  original: string,
  modified: string,
  contextLines: number = 2
): DiffHunk[] {
  const originalLines = original.split("\n");
  const modifiedLines = modified.split("\n");
  const hunks: DiffHunk[] = [];

  // Create a map of line content to track changes
  const originalSet = new Map<string, number[]>();
  originalLines.forEach((line, idx) => {
    const trimmed = line.trim();
    if (!originalSet.has(trimmed)) {
      originalSet.set(trimmed, []);
    }
    originalSet.get(trimmed)!.push(idx);
  });

  const modifiedSet = new Map<string, number[]>();
  modifiedLines.forEach((line, idx) => {
    const trimmed = line.trim();
    if (!modifiedSet.has(trimmed)) {
      modifiedSet.set(trimmed, []);
    }
    modifiedSet.get(trimmed)!.push(idx);
  });

  // Find removed lines (in original but not in modified)
  const removedIndices: number[] = [];
  originalLines.forEach((line, idx) => {
    const trimmed = line.trim();
    if (trimmed && !modifiedSet.has(trimmed)) {
      removedIndices.push(idx);
    }
  });

  // Find added lines (in modified but not in original)
  const addedIndices: number[] = [];
  modifiedLines.forEach((line, idx) => {
    const trimmed = line.trim();
    if (trimmed && !originalSet.has(trimmed)) {
      addedIndices.push(idx);
    }
  });

  // Group consecutive changes into hunks
  let hunkId = 0;

  // Process removed lines
  let i = 0;
  while (i < removedIndices.length) {
    const startIdx = removedIndices[i];
    let endIdx = startIdx;

    // Find consecutive removed lines
    while (
      i + 1 < removedIndices.length &&
      removedIndices[i + 1] <= endIdx + 2
    ) {
      i++;
      endIdx = removedIndices[i];
    }

    const contextBefore = originalLines.slice(
      Math.max(0, startIdx - contextLines),
      startIdx
    );
    const contextAfter = originalLines.slice(
      endIdx + 1,
      Math.min(originalLines.length, endIdx + 1 + contextLines)
    );

    hunks.push({
      id: hunkId++,
      originalStart: startIdx + 1,
      originalEnd: endIdx + 1,
      modifiedStart: -1,
      modifiedEnd: -1,
      originalLines: originalLines.slice(startIdx, endIdx + 1),
      modifiedLines: [],
      contextBefore,
      contextAfter,
      type: "removed",
    });

    i++;
  }

  // Process added lines
  i = 0;
  while (i < addedIndices.length) {
    const startIdx = addedIndices[i];
    let endIdx = startIdx;

    // Find consecutive added lines
    while (i + 1 < addedIndices.length && addedIndices[i + 1] <= endIdx + 2) {
      i++;
      endIdx = addedIndices[i];
    }

    const contextBefore = modifiedLines.slice(
      Math.max(0, startIdx - contextLines),
      startIdx
    );
    const contextAfter = modifiedLines.slice(
      endIdx + 1,
      Math.min(modifiedLines.length, endIdx + 1 + contextLines)
    );

    hunks.push({
      id: hunkId++,
      originalStart: -1,
      originalEnd: -1,
      modifiedStart: startIdx + 1,
      modifiedEnd: endIdx + 1,
      originalLines: [],
      modifiedLines: modifiedLines.slice(startIdx, endIdx + 1),
      contextBefore,
      contextAfter,
      type: "added",
    });

    i++;
  }

  // Sort hunks by position
  hunks.sort((a, b) => {
    const aPos = a.originalStart > 0 ? a.originalStart : a.modifiedStart;
    const bPos = b.originalStart > 0 ? b.originalStart : b.modifiedStart;
    return aPos - bPos;
  });

  // Re-assign IDs after sorting
  hunks.forEach((h, idx) => (h.id = idx));

  return hunks;
}

// ============================================================================
// Diff Statistics
// ============================================================================

interface DiffStats {
  added: number;
  removed: number;
  hunks: number;
  totalOriginal: number;
  totalModified: number;
}

function calculateStats(
  original: string,
  modified: string,
  hunks: DiffHunk[]
): DiffStats {
  const originalLines = original.split("\n");
  const modifiedLines = modified.split("\n");

  let added = 0;
  let removed = 0;

  hunks.forEach((hunk) => {
    if (hunk.type === "added") {
      added += hunk.modifiedLines.length;
    } else if (hunk.type === "removed") {
      removed += hunk.originalLines.length;
    }
  });

  return {
    added,
    removed,
    hunks: hunks.length,
    totalOriginal: originalLines.length,
    totalModified: modifiedLines.length,
  };
}

// ============================================================================
// Hunk Card Component
// ============================================================================

interface HunkCardProps {
  hunk: DiffHunk;
  isActive: boolean;
  onFocus: () => void;
  showContext: boolean;
}

function HunkCard({ hunk, isActive, onFocus, showContext }: HunkCardProps) {
  const lineRange =
    hunk.type === "removed"
      ? `L${hunk.originalStart}${hunk.originalEnd !== hunk.originalStart ? `-${hunk.originalEnd}` : ""}`
      : `L${hunk.modifiedStart}${hunk.modifiedEnd !== hunk.modifiedStart ? `-${hunk.modifiedEnd}` : ""}`;

  const lines = hunk.type === "removed" ? hunk.originalLines : hunk.modifiedLines;
  const lineCount = lines.length;

  return (
    <div
      onClick={onFocus}
      className={cn(
        "group relative rounded-lg border transition-all duration-200 cursor-pointer",
        "hover:shadow-md",
        isActive
          ? "ring-2 ring-primary border-primary/50 shadow-lg"
          : "border-border hover:border-primary/30",
        hunk.type === "added" && "bg-emerald-500/[0.02]",
        hunk.type === "removed" && "bg-rose-500/[0.02]"
      )}
    >
      {/* Hunk Header */}
      <div
        className={cn(
          "flex items-center justify-between px-3 py-2 rounded-t-lg border-b",
          hunk.type === "added" &&
            "bg-emerald-500/10 border-emerald-500/20 text-emerald-700 dark:text-emerald-400",
          hunk.type === "removed" &&
            "bg-rose-500/10 border-rose-500/20 text-rose-700 dark:text-rose-400"
        )}
      >
        <div className="flex items-center gap-2">
          {hunk.type === "added" ? (
            <Plus className="w-3.5 h-3.5" />
          ) : (
            <Minus className="w-3.5 h-3.5" />
          )}
          <span className="text-xs font-semibold uppercase tracking-wide">
            {hunk.type === "added" ? "Added" : "Removed"}
          </span>
          <span className="text-xs font-mono opacity-70">{lineRange}</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs font-mono opacity-60">
            {lineCount} line{lineCount !== 1 ? "s" : ""}
          </span>
          {isActive && (
            <div className="w-2 h-2 rounded-full bg-current animate-pulse" />
          )}
        </div>
      </div>

      {/* Context Before */}
      {showContext && hunk.contextBefore.length > 0 && (
        <div className="px-1 pt-1">
          <div className="rounded bg-muted/30 overflow-hidden">
            {hunk.contextBefore.map((line, idx) => (
              <div
                key={`before-${idx}`}
                className="flex font-mono text-xs text-muted-foreground"
              >
                <span className="w-12 px-2 py-0.5 text-right bg-muted/50 text-muted-foreground/50 select-none shrink-0">
                  {hunk.type === "removed"
                    ? hunk.originalStart - hunk.contextBefore.length + idx
                    : hunk.modifiedStart - hunk.contextBefore.length + idx}
                </span>
                <span className="px-2 py-0.5 whitespace-pre overflow-x-auto">
                  {line || " "}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Changed Lines */}
      <div className="px-1 py-1">
        <div
          className={cn(
            "rounded overflow-hidden",
            hunk.type === "added" && "bg-emerald-500/10",
            hunk.type === "removed" && "bg-rose-500/10"
          )}
        >
          {lines.map((line, idx) => (
            <div
              key={idx}
              className={cn(
                "flex font-mono text-xs",
                hunk.type === "added" &&
                  "text-emerald-800 dark:text-emerald-300",
                hunk.type === "removed" && "text-rose-800 dark:text-rose-300"
              )}
            >
              <span
                className={cn(
                  "w-12 px-2 py-0.5 text-right select-none shrink-0 font-medium",
                  hunk.type === "added" &&
                    "bg-emerald-500/20 text-emerald-600 dark:text-emerald-400",
                  hunk.type === "removed" &&
                    "bg-rose-500/20 text-rose-600 dark:text-rose-400"
                )}
              >
                {hunk.type === "added" ? "+" : "-"}
                {hunk.type === "removed"
                  ? hunk.originalStart + idx
                  : hunk.modifiedStart + idx}
              </span>
              <span className="px-2 py-0.5 whitespace-pre overflow-x-auto flex-1">
                {line || " "}
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* Context After */}
      {showContext && hunk.contextAfter.length > 0 && (
        <div className="px-1 pb-1">
          <div className="rounded bg-muted/30 overflow-hidden">
            {hunk.contextAfter.map((line, idx) => (
              <div
                key={`after-${idx}`}
                className="flex font-mono text-xs text-muted-foreground"
              >
                <span className="w-12 px-2 py-0.5 text-right bg-muted/50 text-muted-foreground/50 select-none shrink-0">
                  {hunk.type === "removed"
                    ? hunk.originalEnd + 1 + idx
                    : hunk.modifiedEnd + 1 + idx}
                </span>
                <span className="px-2 py-0.5 whitespace-pre overflow-x-auto">
                  {line || " "}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ============================================================================
// Main Component
// ============================================================================

export function ConfigDiffViewer({
  original,
  modified,
  originalTitle = "Pre-change",
  modifiedTitle = "Post-change",
  language = "plaintext",
  className,
  defaultExpanded = true,
}: ConfigDiffViewerProps) {
  const { resolvedTheme } = useTheme();
  const [viewMode, setViewMode] = useState<"summary" | "full">("summary");
  const [isExpanded, setIsExpanded] = useState(defaultExpanded);
  const [showContext, setShowContext] = useState(false);
  const [activeHunkIndex, setActiveHunkIndex] = useState(0);
  const [copiedSide, setCopiedSide] = useState<"original" | "modified" | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const hunkRefs = useRef<(HTMLDivElement | null)[]>([]);

  const isDark = resolvedTheme === "dark";

  // Parse hunks
  const hunks = useMemo(
    () => parseDiffHunks(original, modified, 2),
    [original, modified]
  );

  // Calculate stats
  const stats = useMemo(
    () => calculateStats(original, modified, hunks),
    [original, modified, hunks]
  );

  // Keyboard navigation
  useEffect(() => {
    if (viewMode !== "summary" || !isExpanded) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) {
        return;
      }

      if (e.key === "j" || e.key === "ArrowDown") {
        e.preventDefault();
        setActiveHunkIndex((prev) => Math.min(prev + 1, hunks.length - 1));
      } else if (e.key === "k" || e.key === "ArrowUp") {
        e.preventDefault();
        setActiveHunkIndex((prev) => Math.max(prev - 1, 0));
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [viewMode, isExpanded, hunks.length]);

  // Scroll active hunk into view
  useEffect(() => {
    if (viewMode === "summary" && hunkRefs.current[activeHunkIndex]) {
      hunkRefs.current[activeHunkIndex]?.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
      });
    }
  }, [activeHunkIndex, viewMode]);

  const handleCopy = useCallback(
    async (content: string, side: "original" | "modified") => {
      try {
        await navigator.clipboard.writeText(content);
        setCopiedSide(side);
        setTimeout(() => setCopiedSide(null), 2000);
      } catch (err) {
        console.error("Failed to copy:", err);
      }
    },
    []
  );

  const noChanges = hunks.length === 0;

  return (
    <div
      ref={containerRef}
      className={cn(
        "relative overflow-hidden rounded-lg border transition-all duration-300",
        "bg-card shadow-sm",
        className
      )}
    >
      {/* ================================================================== */}
      {/* Header */}
      {/* ================================================================== */}
      <div
        className={cn(
          "relative flex items-center justify-between px-4 py-3",
          "border-b bg-muted/30"
        )}
      >
        {/* Left: Title & Toggle */}
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          className="flex items-center gap-3 group"
        >
          <div
            className={cn(
              "flex items-center justify-center w-8 h-8 rounded-md",
              "bg-primary/10 text-primary",
              "transition-all duration-200",
              "group-hover:bg-primary/20 group-hover:scale-105"
            )}
          >
            <GitCompare className="w-4 h-4" />
          </div>

          <div className="flex flex-col items-start">
            <span className="font-semibold text-sm text-foreground">
              Configuration Diff
            </span>
            <span className="text-xs text-muted-foreground">
              {stats.totalOriginal} → {stats.totalModified} lines
            </span>
          </div>

          <div
            className={cn(
              "ml-2 p-1 rounded transition-all duration-200",
              "text-muted-foreground",
              "group-hover:text-foreground group-hover:bg-muted"
            )}
          >
            {isExpanded ? (
              <ChevronUp className="w-4 h-4" />
            ) : (
              <ChevronDown className="w-4 h-4" />
            )}
          </div>
        </button>

        {/* Center: Stats */}
        <div className="flex items-center gap-3">
          {stats.added > 0 && (
            <div
              className={cn(
                "flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium",
                "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
                "border border-emerald-500/20"
              )}
            >
              <Plus className="w-3 h-3" />
              <span>{stats.added}</span>
            </div>
          )}
          {stats.removed > 0 && (
            <div
              className={cn(
                "flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium",
                "bg-rose-500/10 text-rose-600 dark:text-rose-400",
                "border border-rose-500/20"
              )}
            >
              <Minus className="w-3 h-3" />
              <span>{stats.removed}</span>
            </div>
          )}
          {stats.hunks > 0 && (
            <div
              className={cn(
                "flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium",
                "bg-muted text-muted-foreground",
                "border border-border"
              )}
            >
              <FileText className="w-3 h-3" />
              <span>
                {stats.hunks} change{stats.hunks !== 1 ? "s" : ""}
              </span>
            </div>
          )}
          {noChanges && (
            <div
              className={cn(
                "flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium",
                "bg-muted text-muted-foreground",
                "border border-border"
              )}
            >
              <Check className="w-3 h-3" />
              <span>No changes</span>
            </div>
          )}
        </div>

        {/* Right: Controls */}
        <div className="flex items-center gap-2">
          {/* View Mode Toggle */}
          {!noChanges && (
            <div
              className={cn(
                "flex items-center p-0.5 rounded-md",
                "bg-muted border border-border"
              )}
            >
              <button
                onClick={() => setViewMode("summary")}
                className={cn(
                  "flex items-center gap-1.5 px-2.5 py-1.5 rounded text-xs font-medium",
                  "transition-all duration-200",
                  viewMode === "summary"
                    ? "bg-background text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
                title="Summary view - show only changes"
              >
                <EyeOff className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Summary</span>
              </button>
              <button
                onClick={() => setViewMode("full")}
                className={cn(
                  "flex items-center gap-1.5 px-2.5 py-1.5 rounded text-xs font-medium",
                  "transition-all duration-200",
                  viewMode === "full"
                    ? "bg-background text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
                title="Full view - show complete diff"
              >
                <Columns2 className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Full</span>
              </button>
            </div>
          )}

          {/* Context Toggle (Summary mode only) */}
          {viewMode === "summary" && !noChanges && (
            <button
              onClick={() => setShowContext(!showContext)}
              className={cn(
                "flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs",
                "border border-border bg-background",
                "text-muted-foreground hover:text-foreground",
                "transition-all duration-200 hover:bg-muted",
                showContext && "bg-muted text-foreground"
              )}
              title={showContext ? "Hide context" : "Show context"}
            >
              {showContext ? (
                <Eye className="w-3.5 h-3.5" />
              ) : (
                <EyeOff className="w-3.5 h-3.5" />
              )}
              <span className="hidden sm:inline">Context</span>
            </button>
          )}

          {/* Copy Buttons */}
          <div className="hidden sm:flex items-center gap-1">
            <button
              onClick={() => handleCopy(original, "original")}
              className={cn(
                "flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs",
                "border border-border bg-background",
                "text-muted-foreground hover:text-foreground",
                "transition-all duration-200 hover:bg-muted"
              )}
              title={`Copy ${originalTitle}`}
            >
              {copiedSide === "original" ? (
                <Check className="w-3.5 h-3.5 text-emerald-500" />
              ) : (
                <Copy className="w-3.5 h-3.5" />
              )}
              <span>Pre</span>
            </button>
            <button
              onClick={() => handleCopy(modified, "modified")}
              className={cn(
                "flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs",
                "border border-border bg-background",
                "text-muted-foreground hover:text-foreground",
                "transition-all duration-200 hover:bg-muted"
              )}
              title={`Copy ${modifiedTitle}`}
            >
              {copiedSide === "modified" ? (
                <Check className="w-3.5 h-3.5 text-emerald-500" />
              ) : (
                <Copy className="w-3.5 h-3.5" />
              )}
              <span>Post</span>
            </button>
          </div>
        </div>
      </div>

      {/* ================================================================== */}
      {/* Content */}
      {/* ================================================================== */}
      {isExpanded && (
        <>
          {/* Summary View */}
          {viewMode === "summary" && (
            <div className="relative">
              {/* Keyboard hint */}
              {hunks.length > 1 && (
                <div className="absolute top-2 right-2 z-10 hidden sm:flex items-center gap-1.5 px-2 py-1 rounded bg-muted/80 backdrop-blur-sm text-xs text-muted-foreground">
                  <Keyboard className="w-3 h-3" />
                  <span>j/k to navigate</span>
                </div>
              )}

              {/* Hunks List */}
              {hunks.length > 0 ? (
                <div className="p-4 space-y-3 max-h-[500px] overflow-y-auto">
                  {hunks.map((hunk, idx) => (
                    <div
                      key={hunk.id}
                      ref={(el) => {
                        hunkRefs.current[idx] = el;
                      }}
                    >
                      <HunkCard
                        hunk={hunk}
                        isActive={idx === activeHunkIndex}
                        onFocus={() => setActiveHunkIndex(idx)}
                        showContext={showContext}
                      />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
                  <Check className="w-12 h-12 mb-3 text-emerald-500/50" />
                  <span className="text-sm font-medium">No changes detected</span>
                  <span className="text-xs mt-1">
                    The configurations are identical
                  </span>
                </div>
              )}

              {/* Navigation Footer */}
              {hunks.length > 1 && (
                <div className="flex items-center justify-between px-4 py-2 border-t bg-muted/30">
                  <span className="text-xs text-muted-foreground">
                    Change {activeHunkIndex + 1} of {hunks.length}
                  </span>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() =>
                        setActiveHunkIndex((prev) => Math.max(prev - 1, 0))
                      }
                      disabled={activeHunkIndex === 0}
                      className={cn(
                        "p-1.5 rounded hover:bg-muted transition-colors",
                        activeHunkIndex === 0 && "opacity-30 cursor-not-allowed"
                      )}
                    >
                      <ArrowUp className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() =>
                        setActiveHunkIndex((prev) =>
                          Math.min(prev + 1, hunks.length - 1)
                        )
                      }
                      disabled={activeHunkIndex === hunks.length - 1}
                      className={cn(
                        "p-1.5 rounded hover:bg-muted transition-colors",
                        activeHunkIndex === hunks.length - 1 &&
                          "opacity-30 cursor-not-allowed"
                      )}
                    >
                      <ArrowDown className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Full View - Monaco DiffEditor */}
          {viewMode === "full" && (
            <div className="relative">
              {/* Side Labels */}
              <div className="flex border-b">
                <div
                  className={cn(
                    "flex-1 flex items-center gap-2 px-4 py-2",
                    "bg-rose-500/5 border-r border-rose-500/10",
                    "text-rose-700 dark:text-rose-400"
                  )}
                >
                  <div className="w-2 h-2 rounded-full bg-rose-500/60" />
                  <span className="text-xs font-medium">{originalTitle}</span>
                  <span className="text-xs opacity-60 ml-auto font-mono">
                    {stats.totalOriginal} lines
                  </span>
                </div>
                <div
                  className={cn(
                    "flex-1 flex items-center gap-2 px-4 py-2",
                    "bg-emerald-500/5",
                    "text-emerald-700 dark:text-emerald-400"
                  )}
                >
                  <div className="w-2 h-2 rounded-full bg-emerald-500/60" />
                  <span className="text-xs font-medium">{modifiedTitle}</span>
                  <span className="text-xs opacity-60 ml-auto font-mono">
                    {stats.totalModified} lines
                  </span>
                </div>
              </div>

              {/* Monaco Editor */}
              <div style={{ height: "480px" }}>
                <DiffEditor
                  height="100%"
                  language={language}
                  original={original}
                  modified={modified}
                  theme={isDark ? "vs-dark" : "light"}
                  options={{
                    readOnly: true,
                    domReadOnly: true,
                    renderSideBySide: true,
                    minimap: { enabled: false },
                    scrollBeyondLastLine: false,
                    lineNumbers: "on",
                    lineNumbersMinChars: 4,
                    lineDecorationsWidth: 8,
                    glyphMargin: false,
                    folding: true,
                    foldingStrategy: "indentation",
                    renderOverviewRuler: true,
                    diffWordWrap: "on",
                    fontSize: 13,
                    lineHeight: 20,
                    fontFamily:
                      "'JetBrains Mono', 'Fira Code', 'SF Mono', Menlo, Monaco, 'Courier New', monospace",
                    fontLigatures: true,
                    padding: { top: 12, bottom: 12 },
                    scrollbar: {
                      vertical: "auto",
                      horizontal: "auto",
                      verticalScrollbarSize: 10,
                      horizontalScrollbarSize: 10,
                    },
                    automaticLayout: true,
                    accessibilitySupport: "auto",
                    cursorStyle: "line",
                    cursorBlinking: "solid",
                  }}
                  loading={
                    <div className="flex items-center justify-center h-full bg-muted/20">
                      <div className="flex flex-col items-center gap-3">
                        <div className="relative">
                          <div className="w-8 h-8 border-2 border-primary/30 rounded-full" />
                          <div className="absolute inset-0 w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
                        </div>
                        <span className="text-sm text-muted-foreground">
                          Loading diff viewer...
                        </span>
                      </div>
                    </div>
                  }
                />
              </div>
            </div>
          )}
        </>
      )}

      {/* Collapsed State */}
      {!isExpanded && (
        <button
          onClick={() => setIsExpanded(true)}
          className={cn(
            "w-full py-4 text-center text-sm",
            "text-muted-foreground hover:text-foreground",
            "hover:bg-muted/50 transition-colors duration-200"
          )}
        >
          Click to expand diff view
        </button>
      )}
    </div>
  );
}

export default ConfigDiffViewer;
