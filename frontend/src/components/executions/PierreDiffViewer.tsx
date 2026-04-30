"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import { useTheme } from "next-themes";
import { AlertTriangle, Columns2, Eye, EyeOff, Loader2, Rows3 } from "lucide-react";

import {
  extractPatchRiskAnnotations,
  summarizeRiskAnnotations,
  type PatchRiskAnnotation,
  type RiskSeverity,
} from "@/components/executions/pierreDiffRisk";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

interface PierreDiffViewerProps {
  originalContent: string;
  modifiedContent: string;
  patch: string;
  originalLabel?: string;
  modifiedLabel?: string;
}

const MultiFileDiff = dynamic(
  () => import("./PierrePatchDiff").then((mod) => mod.MultiFileDiff),
  {
    ssr: false,
    loading: () => (
      <div className="flex items-center justify-center p-6 text-sm text-muted-foreground">
        <Loader2 className="mr-2 h-4 w-4 animate-spin" />
        Loading Pierre Diff Viewer...
      </div>
    ),
  }
);

function getSeverityStyles(severity: RiskSeverity) {
  if (severity === "high") {
    return {
      badge: "bg-red-100 text-red-700 border-red-200",
      chip: "bg-red-100/80 text-red-700 border border-red-200",
    };
  }
  if (severity === "medium") {
    return {
      badge: "bg-amber-100 text-amber-700 border-amber-200",
      chip: "bg-amber-100/80 text-amber-700 border border-amber-200",
    };
  }
  return {
    badge: "bg-sky-100 text-sky-700 border-sky-200",
    chip: "bg-sky-100/80 text-sky-700 border border-sky-200",
  };
}

export function PierreDiffViewer({
  originalContent,
  modifiedContent,
  patch,
  originalLabel = "Pre-change Config",
  modifiedLabel = "Post-change Config",
}: PierreDiffViewerProps) {
  const { resolvedTheme } = useTheme();
  const [diffStyle, setDiffStyle] = useState<"split" | "unified">("split");
  const [expandUnchanged, setExpandUnchanged] = useState(false);

  // Force re-render when expandUnchanged changes to reset internal component state
  const diffKey = useMemo(
    () => `${expandUnchanged}-${diffStyle}`,
    [expandUnchanged, diffStyle]
  );
  const riskAnnotations = useMemo(() => extractPatchRiskAnnotations(patch), [patch]);
  const riskSummary = useMemo(
    () => summarizeRiskAnnotations(riskAnnotations),
    [riskAnnotations]
  );
  const themeType = useMemo(() => {
    if (resolvedTheme === "dark") {
      return "dark" as const;
    }
    if (resolvedTheme === "light") {
      return "light" as const;
    }
    return "system" as const;
  }, [resolvedTheme]);

  // Simple CSS hover effect for single-side highlighting
  const hoverCSS = useMemo(() => {
    const bgColor = resolvedTheme === "dark" ? "rgba(255, 255, 255, 0.1)" : "rgba(0, 0, 0, 0.06)";

    return `
      [data-line] {
        transition: background-color 0.15s ease;
      }
      [data-line]:hover {
        background-color: ${bgColor} !important;
      }
    `;
  }, [resolvedTheme]);

  const options = useMemo(
    () => ({
      diffStyle,
      diffIndicators: "bars" as const,
      expandUnchanged,
      hunkSeparators: "line-info" as const,
      lineDiffType: "word" as const,
      overflow: "scroll" as const,
      themeType,
      disableLineNumbers: false,
      unsafeCSS: hoverCSS,
    }),
    [diffStyle, expandUnchanged, themeType, hoverCSS]
  );

  const oldFile = useMemo(
    () => ({
      name: originalLabel,
      contents: originalContent,
      lang: "text" as const,
    }),
    [originalContent, originalLabel]
  );

  const newFile = useMemo(
    () => ({
      name: modifiedLabel,
      contents: modifiedContent,
      lang: "text" as const,
    }),
    [modifiedContent, modifiedLabel]
  );

  const renderAnnotation = (annotation: PatchRiskAnnotation) => {
    const styles = getSeverityStyles(annotation.metadata.severity);
    return (
      <div className="max-w-[220px] rounded-md border bg-background/95 p-1.5 text-[11px] shadow-sm">
        <Badge className={`h-5 text-[10px] font-semibold ${styles.badge}`}>
          {annotation.metadata.severity.toUpperCase()}
        </Badge>
        <div className="mt-1 font-medium text-foreground">{annotation.metadata.label}</div>
        <div className="text-[10px] text-muted-foreground">{annotation.metadata.description}</div>
      </div>
    );
  };

  return (
    <Card>
      <CardContent className="space-y-3 p-3">
        <div className="rounded-md border bg-muted/30 p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="inline-flex items-center gap-1.5 text-sm font-medium">
              <AlertTriangle className="h-4 w-4 text-amber-600" />
              Risk Signals
            </div>
            <Badge variant="outline">{riskSummary.total} findings</Badge>
          </div>

          {riskSummary.total === 0 ? (
            <p className="mt-2 text-xs text-muted-foreground">
              No high-signal risk patterns detected from this diff.
            </p>
          ) : (
            <div className="mt-2 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                {riskSummary.high > 0 && (
                  <Badge className={getSeverityStyles("high").badge}>High {riskSummary.high}</Badge>
                )}
                {riskSummary.medium > 0 && (
                  <Badge className={getSeverityStyles("medium").badge}>
                    Medium {riskSummary.medium}
                  </Badge>
                )}
                {riskSummary.low > 0 && (
                  <Badge className={getSeverityStyles("low").badge}>Low {riskSummary.low}</Badge>
                )}
              </div>

              <div className="flex flex-wrap gap-1.5">
                {riskSummary.topFindings.map((finding) => (
                  <span
                    key={finding.ruleId}
                    className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${getSeverityStyles(finding.severity).chip}`}
                  >
                    {finding.label} x{finding.count}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant={diffStyle === "split" ? "default" : "outline"}
            onClick={() => setDiffStyle("split")}
          >
            <Columns2 className="mr-1.5 h-3.5 w-3.5" />
            Split
          </Button>
          <Button
            type="button"
            size="sm"
            variant={diffStyle === "unified" ? "default" : "outline"}
            onClick={() => setDiffStyle("unified")}
          >
            <Rows3 className="mr-1.5 h-3.5 w-3.5" />
            Unified
          </Button>
          <Button
            type="button"
            size="sm"
            variant={expandUnchanged ? "default" : "outline"}
            onClick={() => setExpandUnchanged((prev) => !prev)}
          >
            {expandUnchanged ? (
              <EyeOff className="mr-1.5 h-3.5 w-3.5" />
            ) : (
              <Eye className="mr-1.5 h-3.5 w-3.5" />
            )}
            {expandUnchanged ? "Collapse Context" : "Expand Context"}
          </Button>
        </div>

        <div className="overflow-hidden rounded-md border">
          <MultiFileDiff
            key={diffKey}
            oldFile={oldFile}
            newFile={newFile}
            options={options}
            lineAnnotations={riskAnnotations}
            renderAnnotation={renderAnnotation}
          />
        </div>
      </CardContent>
    </Card>
  );
}
