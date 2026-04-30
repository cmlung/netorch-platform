"use client";

import React from "react";
import { AlertCircle, AlertTriangle, Info } from "lucide-react";
import type { EditorError } from "./useEditorFeatures";

export interface EditorErrorDisplayProps {
  errors: EditorError[];
  className?: string;
}

export const EditorErrorDisplay: React.FC<EditorErrorDisplayProps> = ({
  errors,
  className = "",
}) => {
  if (errors.length === 0) {
    return null;
  }

  const errorCount = errors.filter((e) => e.severity === "error").length;
  const warningCount = errors.filter((e) => e.severity === "warning").length;
  const infoCount = errors.filter((e) => e.severity === "info").length;

  return (
    <div className={`space-y-2 ${className}`}>
      {/* Summary */}
      <div className="flex items-center gap-4 text-sm">
        {errorCount > 0 && (
          <div className="flex items-center gap-1 text-destructive">
            <AlertCircle className="h-4 w-4" />
            <span>
              {errorCount} error{errorCount !== 1 ? "s" : ""}
            </span>
          </div>
        )}
        {warningCount > 0 && (
          <div className="flex items-center gap-1 text-yellow-600 dark:text-yellow-500">
            <AlertTriangle className="h-4 w-4" />
            <span>
              {warningCount} warning{warningCount !== 1 ? "s" : ""}
            </span>
          </div>
        )}
        {infoCount > 0 && (
          <div className="flex items-center gap-1 text-blue-600 dark:text-blue-500">
            <Info className="h-4 w-4" />
            <span>{infoCount} info</span>
          </div>
        )}
      </div>

      {/* Error list */}
      <div className="space-y-1 max-h-48 overflow-y-auto">
        {errors.map((error, index) => (
          <div
            key={index}
            className={`flex items-start gap-2 p-2 rounded text-sm ${
              error.severity === "error"
                ? "bg-destructive/10 text-destructive"
                : error.severity === "warning"
                  ? "bg-yellow-50 dark:bg-yellow-950/20 text-yellow-700 dark:text-yellow-500"
                  : "bg-blue-50 dark:bg-blue-950/20 text-blue-700 dark:text-blue-500"
            }`}
          >
            {error.severity === "error" && (
              <AlertCircle className="h-4 w-4 mt-0.5 flex-shrink-0" />
            )}
            {error.severity === "warning" && (
              <AlertTriangle className="h-4 w-4 mt-0.5 flex-shrink-0" />
            )}
            {error.severity === "info" && (
              <Info className="h-4 w-4 mt-0.5 flex-shrink-0" />
            )}
            <div className="flex-1">
              <div className="font-medium">
                Line {error.line}, Column {error.column}
              </div>
              <div className="text-xs opacity-90">{error.message}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default EditorErrorDisplay;
