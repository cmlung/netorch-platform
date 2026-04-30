"use client";

import React from "react";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Code2, Maximize2, Minimize2, RotateCcw } from "lucide-react";

export interface EditorToolbarProps {
  language: string;
  onLanguageChange?: (language: string) => void;
  theme?: string;
  onThemeChange?: (theme: string) => void;
  onFormat?: () => void;
  onReset?: () => void;
  isFullscreen?: boolean;
  onToggleFullscreen?: () => void;
  className?: string;
}

export const EditorToolbar: React.FC<EditorToolbarProps> = ({
  language,
  onLanguageChange,
  theme,
  onThemeChange,
  onFormat,
  onReset,
  isFullscreen = false,
  onToggleFullscreen,
  className = "",
}) => {
  return (
    <div
      className={`flex items-center justify-between gap-2 p-2 border-b bg-muted/30 ${className}`}
    >
      <div className="flex items-center gap-2">
        {/* Language selector */}
        {onLanguageChange && (
          <Select value={language} onValueChange={onLanguageChange}>
            <SelectTrigger className="w-32 h-8">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="python">Python</SelectItem>
              <SelectItem value="yaml">YAML</SelectItem>
              <SelectItem value="json">JSON</SelectItem>
              <SelectItem value="javascript">JavaScript</SelectItem>
              <SelectItem value="typescript">TypeScript</SelectItem>
            </SelectContent>
          </Select>
        )}

        {/* Theme selector */}
        {onThemeChange && (
          <Select
            value={theme || "netorch-light"}
            onValueChange={onThemeChange}
          >
            <SelectTrigger className="w-40 h-8">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="netorch-light">Light</SelectItem>
              <SelectItem value="netorch-dark">Dark</SelectItem>
              <SelectItem value="netorch-high-contrast">
                High Contrast
              </SelectItem>
            </SelectContent>
          </Select>
        )}
      </div>

      <div className="flex items-center gap-1">
        {/* Format button */}
        {onFormat && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onFormat}
            className="h-8"
            title="Format document (Shift+Alt+F)"
          >
            <Code2 className="h-4 w-4 mr-1" />
            Format
          </Button>
        )}

        {/* Reset button */}
        {onReset && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onReset}
            className="h-8"
            title="Reset to original"
          >
            <RotateCcw className="h-4 w-4 mr-1" />
            Reset
          </Button>
        )}

        {/* Fullscreen toggle */}
        {onToggleFullscreen && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onToggleFullscreen}
            className="h-8"
            title={isFullscreen ? "Exit fullscreen" : "Enter fullscreen"}
          >
            {isFullscreen ? (
              <Minimize2 className="h-4 w-4" />
            ) : (
              <Maximize2 className="h-4 w-4" />
            )}
          </Button>
        )}
      </div>
    </div>
  );
};

export default EditorToolbar;
