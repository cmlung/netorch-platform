"use client";

import React, { useState, useRef } from "react";
import { CodeEditor, type CodeEditorProps } from "./CodeEditor";
import { EditorToolbar } from "./EditorToolbar";
import { EditorErrorDisplay } from "./EditorErrorDisplay";
import type { EditorError } from "./useEditorFeatures";

export interface CodeEditorWithToolbarProps
  extends Omit<CodeEditorProps, "theme" | "language"> {
  initialLanguage?: CodeEditorProps["language"];
  initialTheme?: CodeEditorProps["theme"];
  showToolbar?: boolean;
  showErrors?: boolean;
  allowLanguageChange?: boolean;
  allowThemeChange?: boolean;
  allowFormat?: boolean;
  allowReset?: boolean;
  allowFullscreen?: boolean;
  onReset?: () => void;
  originalValue?: string;
}

export const CodeEditorWithToolbar: React.FC<CodeEditorWithToolbarProps> = ({
  initialLanguage = "python",
  initialTheme, // Don't set default, let CodeEditor handle it
  showToolbar = true,
  showErrors = true,
  allowLanguageChange = false,
  allowThemeChange = true,
  allowFormat = true,
  allowReset = false,
  allowFullscreen = true,
  onReset,
  originalValue,
  value,
  onChange,
  ...editorProps
}) => {
  const [language, setLanguage] = useState(initialLanguage);
  const [theme, setTheme] = useState<
    | "light"
    | "dark"
    | "netorch-light"
    | "netorch-dark"
    | "netorch-high-contrast"
    | undefined
  >(initialTheme);
  const [errors, setErrors] = useState<EditorError[]>([]);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const editorRef = useRef<any>(null);

  const handleFormat = async () => {
    if (editorRef.current) {
      await editorRef.current.formatDocument();
    }
  };

  const handleReset = () => {
    if (onReset) {
      onReset();
    } else if (originalValue !== undefined && onChange) {
      onChange(originalValue);
    }
  };

  const handleToggleFullscreen = () => {
    if (!containerRef.current) return;

    if (!isFullscreen) {
      if (containerRef.current.requestFullscreen) {
        containerRef.current.requestFullscreen();
      }
    } else {
      if (document.exitFullscreen) {
        document.exitFullscreen();
      }
    }
    setIsFullscreen(!isFullscreen);
  };

  const handleLanguageChange = (newLanguage: string) => {
    setLanguage(newLanguage as typeof language);
  };

  const handleThemeChange = (newTheme: string) => {
    setTheme(
      newTheme as
        | "light"
        | "dark"
        | "netorch-light"
        | "netorch-dark"
        | "netorch-high-contrast"
    );
  };

  // Listen for fullscreen changes
  React.useEffect(() => {
    const handleFullscreenChange = () => {
      setIsFullscreen(!!document.fullscreenElement);
    };

    document.addEventListener("fullscreenchange", handleFullscreenChange);
    return () => {
      document.removeEventListener("fullscreenchange", handleFullscreenChange);
    };
  }, []);

  return (
    <div
      ref={containerRef}
      className={`flex flex-col ${isFullscreen ? "h-screen bg-background" : ""}`}
    >
      {showToolbar && (
        <EditorToolbar
          language={language}
          onLanguageChange={
            allowLanguageChange ? handleLanguageChange : undefined
          }
          theme={theme}
          onThemeChange={allowThemeChange ? handleThemeChange : undefined}
          onFormat={allowFormat ? handleFormat : undefined}
          onReset={
            allowReset || originalValue !== undefined ? handleReset : undefined
          }
          isFullscreen={isFullscreen}
          onToggleFullscreen={
            allowFullscreen ? handleToggleFullscreen : undefined
          }
        />
      )}

      <CodeEditor
        ref={editorRef}
        value={value}
        onChange={onChange}
        language={language}
        theme={theme}
        onErrors={setErrors}
        {...editorProps}
      />

      {showErrors && errors.length > 0 && (
        <div className="p-2 border-t">
          <EditorErrorDisplay errors={errors} />
        </div>
      )}
    </div>
  );
};

export default CodeEditorWithToolbar;
