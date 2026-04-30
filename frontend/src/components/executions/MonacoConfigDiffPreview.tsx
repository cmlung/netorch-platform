"use client";

import { useMemo } from "react";
import { DiffEditor } from "@monaco-editor/react";
import { useTheme } from "next-themes";

import { cn } from "@/lib/utils";

interface MonacoConfigDiffPreviewProps {
  originalContent: string;
  modifiedContent: string;
  originalLabel?: string;
  modifiedLabel?: string;
  className?: string;
}

export function MonacoConfigDiffPreview({
  originalContent,
  modifiedContent,
  originalLabel = "Pre-change Config",
  modifiedLabel = "Post-change Config",
  className,
}: MonacoConfigDiffPreviewProps) {
  const { resolvedTheme } = useTheme();
  const monacoTheme = resolvedTheme === "dark" ? "vs-dark" : "light";

  // CSS for hover line highlight (memoized to avoid recalculation)
  const hoverStyle = useMemo(() => {
    const bgColor = resolvedTheme === "dark"
      ? "rgba(255, 255, 255, 0.1)"
      : "rgba(0, 0, 0, 0.04)";
    return `
      .monaco-diff-preview .view-line:hover {
        background-color: ${bgColor} !important;
        transition: background-color 0.15s ease;
      }
    `;
  }, [resolvedTheme]);

  return (
    <div className={cn("overflow-hidden rounded-lg border", className)}>
      <style>{hoverStyle}</style>
      <div className="flex border-b">
        <div className="flex-1 bg-rose-500/5 px-3 py-2 text-xs font-medium text-rose-700 dark:text-rose-400">
          {originalLabel}
        </div>
        <div className="flex-1 border-l bg-emerald-500/5 px-3 py-2 text-xs font-medium text-emerald-700 dark:text-emerald-400">
          {modifiedLabel}
        </div>
      </div>
      <div className="monaco-diff-preview h-[420px]">
        <DiffEditor
          height="100%"
          language="plaintext"
          original={originalContent}
          modified={modifiedContent}
          theme={monacoTheme}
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
            renderOverviewRuler: true,
            diffWordWrap: "on",
            fontSize: 12,
            lineHeight: 20,
            fontLigatures: true,
            automaticLayout: true,
            hideUnchangedRegions: {
              enabled: true,
              revealLineCount: 3,
              minimumLineCount: 5,
            },
          }}
        />
      </div>
    </div>
  );
}
