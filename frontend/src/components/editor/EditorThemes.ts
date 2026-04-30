import type { editor } from "monaco-editor";

// Custom theme definitions for Monaco Editor
export const customThemes: Record<string, editor.IStandaloneThemeData> = {
  // NetOrch Light Theme
  "netorch-light": {
    base: "vs",
    inherit: true,
    rules: [
      { token: "comment", foreground: "6a737d", fontStyle: "italic" },
      { token: "keyword", foreground: "d73a49", fontStyle: "bold" },
      { token: "string", foreground: "032f62" },
      { token: "number", foreground: "005cc5" },
      { token: "regexp", foreground: "032f62" },
      { token: "type", foreground: "6f42c1" },
      { token: "class", foreground: "6f42c1", fontStyle: "bold" },
      { token: "function", foreground: "6f42c1" },
      { token: "variable", foreground: "e36209" },
      { token: "constant", foreground: "005cc5" },
      { token: "operator", foreground: "d73a49" },
    ],
    colors: {
      "editor.background": "#ffffff",
      "editor.foreground": "#24292e",
      "editor.lineHighlightBackground": "#f6f8fa",
      "editor.selectionBackground": "#c8e1ff",
      "editorCursor.foreground": "#24292e",
      "editorWhitespace.foreground": "#d1d5da",
      "editorLineNumber.foreground": "#959da5",
      "editorLineNumber.activeForeground": "#24292e",
    },
  },

  // NetOrch Dark Theme
  "netorch-dark": {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "comment", foreground: "6a737d", fontStyle: "italic" },
      { token: "keyword", foreground: "f97583", fontStyle: "bold" },
      { token: "string", foreground: "9ecbff" },
      { token: "number", foreground: "79b8ff" },
      { token: "regexp", foreground: "9ecbff" },
      { token: "type", foreground: "b392f0" },
      { token: "class", foreground: "b392f0", fontStyle: "bold" },
      { token: "function", foreground: "b392f0" },
      { token: "variable", foreground: "ffab70" },
      { token: "constant", foreground: "79b8ff" },
      { token: "operator", foreground: "f97583" },
    ],
    colors: {
      "editor.background": "#0d1117",
      "editor.foreground": "#c9d1d9",
      "editor.lineHighlightBackground": "#161b22",
      "editor.selectionBackground": "#1f6feb",
      "editorCursor.foreground": "#c9d1d9",
      "editorWhitespace.foreground": "#484f58",
      "editorLineNumber.foreground": "#6e7681",
      "editorLineNumber.activeForeground": "#c9d1d9",
    },
  },

  // High Contrast Theme
  "netorch-high-contrast": {
    base: "hc-black",
    inherit: true,
    rules: [
      { token: "comment", foreground: "7ca668", fontStyle: "italic" },
      { token: "keyword", foreground: "569cd6", fontStyle: "bold" },
      { token: "string", foreground: "ce9178" },
      { token: "number", foreground: "b5cea8" },
      { token: "regexp", foreground: "d16969" },
      { token: "type", foreground: "4ec9b0" },
      { token: "class", foreground: "4ec9b0", fontStyle: "bold" },
      { token: "function", foreground: "dcdcaa" },
      { token: "variable", foreground: "9cdcfe" },
      { token: "constant", foreground: "4fc1ff" },
      { token: "operator", foreground: "d4d4d4" },
    ],
    colors: {
      "editor.background": "#000000",
      "editor.foreground": "#ffffff",
      "editor.lineHighlightBackground": "#0a0a0a",
      "editor.selectionBackground": "#264f78",
      "editorCursor.foreground": "#ffffff",
      "editorWhitespace.foreground": "#505050",
      "editorLineNumber.foreground": "#858585",
      "editorLineNumber.activeForeground": "#ffffff",
    },
  },
};

// Theme names for easy access
export const themeNames = Object.keys(customThemes) as Array<
  keyof typeof customThemes
>;

// Default theme mapping
export const defaultThemeMap: Record<string, string> = {
  light: "netorch-light",
  dark: "netorch-dark",
  "high-contrast": "netorch-high-contrast",
};
