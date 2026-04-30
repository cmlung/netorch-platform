"use client";

import React, { useRef, useEffect, useState } from "react";
import Editor, { OnMount, Monaco } from "@monaco-editor/react";
import { useTheme } from "next-themes";
import type { editor } from "monaco-editor";
import { customThemes } from "./EditorThemes";
import { useEditorFeatures, type EditorError } from "./useEditorFeatures";
import { configureMonacoYaml } from "monaco-yaml";

export interface CodeEditorProps {
  value: string;
  onChange?: (value: string | undefined) => void;
  language?: "python" | "yaml" | "json" | "javascript" | "typescript" | "plaintext";
  height?: string;
  readOnly?: boolean;
  theme?:
    | "light"
    | "dark"
    | "netorch-light"
    | "netorch-dark"
    | "netorch-high-contrast";
  fontSize?: number;
  minimap?: boolean;
  lineNumbers?: "on" | "off" | "relative";
  wordWrap?: "on" | "off" | "wordWrapColumn" | "bounded";
  className?: string;
  onValidate?: (markers: editor.IMarker[]) => void;
  onErrors?: (errors: EditorError[]) => void;
  customValidation?: (value: string) => EditorError[];
  enableAutocomplete?: boolean;
  enableValidation?: boolean;
}

export interface CodeEditorRef {
  formatDocument: () => Promise<void>;
  getValue: () => string;
  setValue: (value: string) => void;
}

export const CodeEditor = React.forwardRef<CodeEditorRef, CodeEditorProps>(
  (
    {
      value,
      onChange,
      language = "python",
      height = "100%",
      readOnly = false,
      theme: propTheme,
      fontSize = 14,
      minimap = true,
      lineNumbers = "on",
      wordWrap = "on",
      className = "",
      onValidate,
      onErrors,
      customValidation,
      enableAutocomplete = true,
      enableValidation = true,
    },
    ref
  ) => {
    const { resolvedTheme } = useTheme();
    const editorRef = useRef<editor.IStandaloneCodeEditor | null>(null);
    const monacoRef = useRef<Monaco | null>(null);
    const [isMonacoYamlConfigured, setIsMonacoYamlConfigured] = useState(false);
    const completionProvidersRef = useRef<Array<{ dispose: () => void }>>([]);

    // Use editor features hook
    const { initializeFeatures, errors } = useEditorFeatures({
      language,
      enableValidation,
      enableAutocomplete,
      customValidation,
    });

    // Determine theme based on prop or system theme
    const getEditorTheme = () => {
      if (propTheme) {
        // If custom theme is specified, use it
        if (propTheme.startsWith("netorch-")) {
          return propTheme;
        }
        return propTheme;
      }
      // Use resolved theme (handles "system" preference correctly)
      return resolvedTheme === "dark" ? "netorch-dark" : "netorch-light";
    };

    const editorTheme = getEditorTheme();

    // Notify parent of errors
    useEffect(() => {
      if (onErrors) {
        onErrors(errors);
      }
    }, [errors, onErrors]);

    // Cleanup completion providers on unmount
    useEffect(() => {
      return () => {
        completionProvidersRef.current.forEach((disposable) =>
          disposable.dispose()
        );
        completionProvidersRef.current = [];
      };
    }, []);

    const handleEditorDidMount: OnMount = (editor, monaco) => {
      console.log("[Editor] Editor mounted, language:", language);
      editorRef.current = editor;
      monacoRef.current = monaco;

      // Register custom themes
      Object.entries(customThemes).forEach(([themeName, themeData]) => {
        monaco.editor.defineTheme(themeName, themeData);
      });

      // Configure monaco-yaml (only once)
      if (language === "yaml" && !isMonacoYamlConfigured) {
        console.log("[Editor] Configuring monaco-yaml");
        try {
          configureMonacoYaml(monaco, {
            enableSchemaRequest: true,
            format: true,
            validate: true,
            hover: true,
            completion: true,
            schemas: [],
          });
          setIsMonacoYamlConfigured(true);
          console.log("[Editor] monaco-yaml configured successfully");
        } catch (error) {
          console.error("[Editor] Failed to configure monaco-yaml:", error);
        }
      }

      // Initialize advanced features
      initializeFeatures(monaco, editor);

      // Configure Python language features
      if (language === "python") {
        console.log("[Editor] Configuring Python language");
        const disposable = configurePythonLanguage(monaco);
        completionProvidersRef.current.push(disposable);
      }

      // Configure YAML/Ansible language features (additional autocomplete)
      if (language === "yaml") {
        console.log("[Editor] Configuring YAML language");
        const disposable = configureYamlLanguage(monaco);
        completionProvidersRef.current.push(disposable);

        // Test: manually trigger suggest
        setTimeout(() => {
          console.log("[Editor] Testing YAML autocomplete...");
          editor.trigger("test", "editor.action.triggerSuggest", {});
        }, 1000);
      }

      // Set up validation callback
      if (onValidate) {
        const model = editor.getModel();
        if (model) {
          monaco.editor.onDidChangeMarkers(() => {
            const markers = monaco.editor.getModelMarkers({
              resource: model.uri,
            });
            onValidate(markers);
          });
        }
      }
    };

    const handleEditorChange = (value: string | undefined) => {
      if (onChange) {
        onChange(value);
      }
    };

    const editorOptions: editor.IStandaloneEditorConstructionOptions = {
      readOnly,
      fontSize,
      minimap: {
        enabled: minimap,
      },
      lineNumbers,
      wordWrap,
      automaticLayout: true,
      scrollBeyondLastLine: false,
      tabSize: language === "python" ? 4 : 2,
      insertSpaces: true,
      formatOnPaste: true,
      formatOnType: true,
      suggestOnTriggerCharacters: true,
      quickSuggestions: {
        other: true,
        comments: false,
        strings: language === "yaml" ? true : false, // Enable in YAML strings for Ansible values
      },
      // Suggest as you type
      suggest: {
        showWords: true,
        showSnippets: true,
        showKeywords: true,
      },
      parameterHints: {
        enabled: true,
      },
      folding: true,
      foldingStrategy: "indentation",
      showFoldingControls: "always",
      matchBrackets: "always",
      autoClosingBrackets: "always",
      autoClosingQuotes: "always",
      autoIndent: "full",
      renderWhitespace: "selection",
      renderLineHighlight: "all",
      cursorBlinking: "smooth",
      smoothScrolling: true,
      // Enable IntelliSense
      acceptSuggestionOnCommitCharacter: true,
      acceptSuggestionOnEnter: "on",
      snippetSuggestions: "top",
      wordBasedSuggestions: "matchingDocuments",
      // Enable hover
      hover: {
        enabled: true,
        delay: 300,
      },
    };

    // Expose methods to parent component
    React.useImperativeHandle(ref, () => ({
      formatDocument: async () => {
        console.log("[Format] formatDocument called, language:", language);
        if (!editorRef.current || !monacoRef.current) {
          console.log("[Format] No editor or monaco ref");
          return;
        }

        try {
          const model = editorRef.current.getModel();
          if (!model) {
            console.log("[Format] No model");
            return;
          }

          const currentValue = model.getValue();
          console.log("[Format] Current value length:", currentValue.length);
          let formatted = currentValue;

          // Format based on language
          if (language === "yaml") {
            console.log("[Format] Formatting YAML");
            try {
              // Stage 1: Try js-yaml for syntactically correct YAML
              const yaml = await import("js-yaml");

              console.log("[Format] Stage 1: Trying js-yaml parser");
              const parsed = yaml.load(currentValue);

              // Re-serialize with proper formatting
              formatted = yaml.dump(parsed, {
                indent: 2,
                lineWidth: 80,
                noRefs: true,
                sortKeys: false,
                flowLevel: -1, // Use block style
              });

              console.log("[Format] Stage 1: js-yaml formatted successfully");
            } catch (error) {
              console.log(
                "[Format] Stage 1 failed, trying Stage 2: Tolerant formatter"
              );

              // Stage 2: Use tolerant line-by-line formatter
              try {
                formatted = formatYamlTolerant(currentValue);
                console.log("[Format] Stage 2: Tolerant formatter succeeded");

                // Show a helpful message
                console.log(
                  "[Format] YAML has syntax errors but was formatted anyway"
                );
              } catch (tolerantError) {
                console.error("[Format] Stage 2 also failed:", tolerantError);

                // Show error message
                if (error instanceof Error) {
                  const errorMsg = error.message;
                  let helpText = "YAML 有語法錯誤，已嘗試自動修復格式。\n\n";
                  helpText += "如果格式仍不正確，請檢查：\n";
                  helpText += "• 冒號後面需要空格 (key: value)\n";
                  helpText += "• 使用空格縮排，不要使用 tab\n";
                  helpText += "• List items (-) 的屬性需要正確縮排\n";
                  helpText += "• 確保沒有重複的 key\n";

                  console.warn(
                    `[Format] ${helpText}\nOriginal error: ${errorMsg}`
                  );
                }

                // Keep original content as last resort
                formatted = currentValue;
              }
            }
          } else if (language === "python") {
            // Simple Python formatting (Prettier doesn't support Python)
            formatted = formatPython(currentValue);
          } else if (language === "json") {
            console.log("[Format] Formatting JSON with Prettier");
            const prettier = (await import("prettier/standalone")).default;
            const babelPlugin = await import("prettier/plugins/babel");
            const estreePlugin = await import("prettier/plugins/estree");

            formatted = await prettier.format(currentValue, {
              parser: "json",
              plugins: [babelPlugin.default, estreePlugin.default],
              tabWidth: 2,
              printWidth: 80,
            });
          } else if (language === "javascript" || language === "typescript") {
            console.log("[Format] Formatting JS/TS with Prettier");
            const prettier = (await import("prettier/standalone")).default;
            const babelPlugin = await import("prettier/plugins/babel");
            const estreePlugin = await import("prettier/plugins/estree");

            formatted = await prettier.format(currentValue, {
              parser: language === "typescript" ? "typescript" : "babel",
              plugins: [babelPlugin.default, estreePlugin.default],
              tabWidth: 2,
              printWidth: 80,
              semi: true,
              singleQuote: true,
            });
          }

          // Apply formatted text
          console.log("[Format] Formatted length:", formatted.length);
          if (formatted !== currentValue) {
            console.log("[Format] Applying formatted text");
            model.setValue(formatted);
          } else {
            console.log("[Format] No changes needed");
          }
        } catch (error) {
          console.error("[Format] Error:", error);
        }
      },
      getValue: () => {
        return editorRef.current?.getValue() || "";
      },
      setValue: (value: string) => {
        editorRef.current?.setValue(value);
      },
    }));

    return (
      <div className={`h-full border rounded-md overflow-hidden ${className}`}>
        <Editor
          height={height}
          language={language}
          value={value}
          onChange={handleEditorChange}
          onMount={handleEditorDidMount}
          theme={editorTheme}
          options={editorOptions}
          loading={
            <div className="flex items-center justify-center h-full">
              <div className="text-sm text-muted-foreground">
                Loading editor...
              </div>
            </div>
          }
        />
      </div>
    );
  }
);

CodeEditor.displayName = "CodeEditor";

// Configure Python language features
function configurePythonLanguage(monaco: Monaco) {
  // Python keywords
  const pythonKeywords = [
    "False",
    "None",
    "True",
    "and",
    "as",
    "assert",
    "async",
    "await",
    "break",
    "class",
    "continue",
    "def",
    "del",
    "elif",
    "else",
    "except",
    "finally",
    "for",
    "from",
    "global",
    "if",
    "import",
    "in",
    "is",
    "lambda",
    "nonlocal",
    "not",
    "or",
    "pass",
    "raise",
    "return",
    "try",
    "while",
    "with",
    "yield",
  ];

  // Python built-in functions
  const pythonBuiltins = [
    "abs",
    "all",
    "any",
    "ascii",
    "bin",
    "bool",
    "bytearray",
    "bytes",
    "callable",
    "chr",
    "classmethod",
    "compile",
    "complex",
    "delattr",
    "dict",
    "dir",
    "divmod",
    "enumerate",
    "eval",
    "exec",
    "filter",
    "float",
    "format",
    "frozenset",
    "getattr",
    "globals",
    "hasattr",
    "hash",
    "help",
    "hex",
    "id",
    "input",
    "int",
    "isinstance",
    "issubclass",
    "iter",
    "len",
    "list",
    "locals",
    "map",
    "max",
    "memoryview",
    "min",
    "next",
    "object",
    "oct",
    "open",
    "ord",
    "pow",
    "print",
    "property",
    "range",
    "repr",
    "reversed",
    "round",
    "set",
    "setattr",
    "slice",
    "sorted",
    "staticmethod",
    "str",
    "sum",
    "super",
    "tuple",
    "type",
    "vars",
    "zip",
  ];

  // Network automation libraries
  const networkLibraries = [
    "netmiko",
    "napalm",
    "paramiko",
    "requests",
    "json",
    "yaml",
    "os",
    "sys",
    "re",
  ];

  // Python snippets
  const pythonSnippets = [
    {
      label: "def (function)",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText: "def ${1:function_name}(${2:params}):\n    ${3:pass}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Function definition",
      detail: "Snippet",
    },
    {
      label: "class",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText:
        "class ${1:ClassName}:\n    def __init__(self${2:, params}):\n        ${3:pass}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Class definition",
      detail: "Snippet",
    },
    {
      label: "try-except",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText:
        "try:\n    ${1:pass}\nexcept ${2:Exception} as e:\n    ${3:pass}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Try-except block",
      detail: "Snippet",
    },
    {
      label: "if-main",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText: 'if __name__ == "__main__":\n    ${1:pass}',
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Main guard",
      detail: "Snippet",
    },
  ];

  // Register completion provider for Python
  return monaco.languages.registerCompletionItemProvider("python", {
    provideCompletionItems: (model, position) => {
      const word = model.getWordUntilPosition(position);
      const range = {
        startLineNumber: position.lineNumber,
        endLineNumber: position.lineNumber,
        startColumn: word.startColumn,
        endColumn: word.endColumn,
      };

      const suggestions = [
        // Keywords
        ...pythonKeywords.map((keyword) => ({
          label: keyword,
          kind: monaco.languages.CompletionItemKind.Keyword,
          insertText: keyword,
          detail: "Keyword",
          range,
        })),
        // Built-in functions
        ...pythonBuiltins.map((builtin) => ({
          label: builtin,
          kind: monaco.languages.CompletionItemKind.Function,
          insertText: builtin,
          detail: "Built-in function",
          range,
        })),
        // Network libraries
        ...networkLibraries.map((lib) => ({
          label: lib,
          kind: monaco.languages.CompletionItemKind.Module,
          insertText: lib,
          detail: "Module",
          range,
        })),
        // Snippets
        ...pythonSnippets.map((snippet) => ({
          ...snippet,
          range,
        })),
      ];

      return { suggestions };
    },
  });
}

// Configure YAML/Ansible language features
function configureYamlLanguage(monaco: Monaco) {
  console.log("Configuring YAML language features...");

  // Ansible keywords
  const ansibleKeywords = [
    "hosts",
    "tasks",
    "name",
    "become",
    "become_user",
    "vars",
    "when",
    "loop",
    "with_items",
    "register",
    "debug",
    "set_fact",
    "include",
    "import_tasks",
    "block",
    "rescue",
    "always",
    "notify",
    "handlers",
    "roles",
    "gather_facts",
    "tags",
    "gather_subset",
    "connection",
    "remote_user",
    "port",
    "environment",
    "no_log",
    "changed_when",
    "failed_when",
    "ignore_errors",
    "delegate_to",
    "run_once",
    "serial",
  ];

  // Ansible modules (network-focused)
  const ansibleModules = [
    "ios_command",
    "ios_config",
    "eos_command",
    "eos_config",
    "nxos_command",
    "nxos_config",
    "junos_command",
    "junos_config",
    "vyos_command",
    "vyos_config",
    "debug",
    "copy",
    "file",
    "template",
    "service",
    "command",
    "shell",
    "apt",
    "yum",
    "user",
    "group",
    "lineinfile",
    "blockinfile",
  ];

  // YAML keywords
  const yamlKeywords = ["true", "false", "yes", "no", "null"];

  // YAML/Ansible snippets
  const yamlSnippets = [
    {
      label: "playbook (basic)",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText:
        "---\n- name: ${1:Playbook name}\n  hosts: ${2:all}\n  gather_facts: ${3:yes}\n  tasks:\n    - name: ${4:Task name}\n      ${5:module}:\n        ${6:param}: ${7:value}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Basic Ansible playbook template",
      detail: "Snippet",
    },
    {
      label: "task (basic)",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText:
        "- name: ${1:Task name}\n  ${2:module}:\n    ${3:param}: ${4:value}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Basic Ansible task",
      detail: "Snippet",
    },
    {
      label: "task (with register)",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText:
        "- name: ${1:Task name}\n  ${2:module}:\n    ${3:param}: ${4:value}\n  register: ${5:result}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Ansible task with register",
      detail: "Snippet",
    },
    {
      label: "task (with when)",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText:
        "- name: ${1:Task name}\n  ${2:module}:\n    ${3:param}: ${4:value}\n  when: ${5:condition}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Ansible task with conditional",
      detail: "Snippet",
    },
    {
      label: "task (with loop)",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText:
        "- name: ${1:Task name}\n  ${2:module}:\n    ${3:param}: {{ item }}\n  loop:\n    - ${4:item1}\n    - ${5:item2}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Ansible task with loop",
      detail: "Snippet",
    },
    {
      label: "block (with rescue)",
      kind: monaco.languages.CompletionItemKind.Snippet,
      insertText:
        "- block:\n    - name: ${1:Task name}\n      ${2:module}:\n        ${3:param}: ${4:value}\n  rescue:\n    - name: ${5:Rescue task}\n      debug:\n        msg: ${6:Error occurred}",
      insertTextRules:
        monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet,
      documentation: "Ansible block with rescue",
      detail: "Snippet",
    },
  ];

  // Register completion provider for YAML
  const disposable = monaco.languages.registerCompletionItemProvider("yaml", {
    // Trigger on any character to provide better autocomplete experience
    triggerCharacters: [" ", ":", "-", "\n"],
    provideCompletionItems: (model, position) => {
      console.log("YAML autocomplete triggered at position:", position);

      const word = model.getWordUntilPosition(position);
      const range = {
        startLineNumber: position.lineNumber,
        endLineNumber: position.lineNumber,
        startColumn: word.startColumn,
        endColumn: word.endColumn,
      };

      const suggestions = [
        // YAML keywords
        ...yamlKeywords.map((keyword) => ({
          label: keyword,
          kind: monaco.languages.CompletionItemKind.Keyword,
          insertText: keyword,
          detail: "YAML keyword",
          range,
        })),
        // Ansible keywords
        ...ansibleKeywords.map((keyword) => ({
          label: keyword,
          kind: monaco.languages.CompletionItemKind.Property,
          insertText: keyword,
          detail: "Ansible keyword",
          documentation: `Ansible playbook keyword: ${keyword}`,
          range,
        })),
        // Ansible modules
        ...ansibleModules.map((module) => ({
          label: module,
          kind: monaco.languages.CompletionItemKind.Function,
          insertText: module,
          detail: "Ansible module",
          documentation: `Ansible module: ${module}`,
          range,
        })),
        // Snippets
        ...yamlSnippets.map((snippet) => ({
          ...snippet,
          range,
        })),
      ];

      console.log("Returning", suggestions.length, "suggestions");
      return { suggestions };
    },
  });

  console.log("YAML completion provider registered:", disposable);
  return disposable;
}

// Improved Python formatter (since Prettier doesn't support Python)
function formatPython(code: string): string {
  const lines = code.split("\n");
  const formatted: string[] = [];
  let indentLevel = 0;
  const indentSize = 4;
  let previousLineWasEmpty = false;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    // Handle empty lines
    if (!trimmed) {
      // Avoid multiple consecutive empty lines
      if (!previousLineWasEmpty) {
        formatted.push("");
        previousLineWasEmpty = true;
      }
      continue;
    }
    previousLineWasEmpty = false;

    // Decrease indent for certain keywords
    if (
      trimmed.startsWith("except") ||
      trimmed.startsWith("elif") ||
      trimmed.startsWith("else:") ||
      trimmed.startsWith("finally:")
    ) {
      indentLevel = Math.max(0, indentLevel - 1);
    }

    // Format the line
    let formattedLine = trimmed;

    // Add space after commas (if not already present)
    formattedLine = formattedLine.replace(/,(?!\s)/g, ", ");

    // Add space around operators (basic)
    formattedLine = formattedLine
      .replace(/([^=!<>])=([^=])/g, "$1 = $2") // assignment
      .replace(/([^=!<>])==([^=])/g, "$1 == $2") // equality
      .replace(/!=(?!=)/g, " != ") // not equal
      .replace(/<=(?!=)/g, " <= ") // less than or equal
      .replace(/>=(?!=)/g, " >= ") // greater than or equal
      .replace(/([^<])< /g, "$1 < ") // less than
      .replace(/([^>])> /g, "$1 > "); // greater than

    // Apply indentation
    const indent = " ".repeat(indentLevel * indentSize);
    formatted.push(indent + formattedLine);

    // Increase indent after colon
    if (trimmed.endsWith(":")) {
      indentLevel++;
    }

    // Decrease indent after return, pass, break, continue (if not followed by colon)
    if (
      (trimmed === "pass" ||
        trimmed === "break" ||
        trimmed === "continue" ||
        trimmed.startsWith("return") ||
        trimmed.startsWith("raise")) &&
      i < lines.length - 1
    ) {
      const nextLine = lines[i + 1].trim();
      if (
        nextLine &&
        !nextLine.startsWith("except") &&
        !nextLine.startsWith("elif") &&
        !nextLine.startsWith("else:") &&
        !nextLine.startsWith("finally:")
      ) {
        indentLevel = Math.max(0, indentLevel - 1);
      }
    }

    // Add blank line before class and function definitions (PEP 8)
    if (
      (trimmed.startsWith("class ") || trimmed.startsWith("def ")) &&
      i > 0 &&
      formatted.length > 0 &&
      formatted[formatted.length - 1] !== ""
    ) {
      formatted.splice(formatted.length - 1, 0, "");
    }
  }

  // Ensure file ends with newline
  return formatted.join("\n") + "\n";
}

// Tolerant YAML formatter - handles syntax errors gracefully
function formatYamlTolerant(yaml: string): string {
  const lines = yaml.split("\n");
  const formatted: string[] = [];
  let currentIndent = 0;
  const indentSize = 2;
  let previousLineWasEmpty = false;
  let inListItem = false;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    // Handle empty lines (avoid multiple consecutive empty lines)
    if (!trimmed) {
      if (!previousLineWasEmpty && formatted.length > 0) {
        formatted.push("");
        previousLineWasEmpty = true;
      }
      continue;
    }
    previousLineWasEmpty = false;

    // Preserve comments
    if (trimmed.startsWith("#")) {
      const indent = " ".repeat(currentIndent * indentSize);
      formatted.push(`${indent}${trimmed}`);
      continue;
    }

    // Handle document separators
    if (trimmed === "---" || trimmed === "...") {
      formatted.push(trimmed);
      currentIndent = 0;
      inListItem = false;
      continue;
    }

    // Handle list items (lines starting with -)
    if (trimmed.startsWith("- ")) {
      const content = trimmed.substring(2).trim();
      const indent = " ".repeat(currentIndent * indentSize);

      // Check if it's a key-value pair in the list item
      if (content.includes(":")) {
        const colonIndex = content.indexOf(":");
        const key = content.substring(0, colonIndex).trim();
        const value = content.substring(colonIndex + 1).trim();

        // Fix missing space after colon
        if (value) {
          formatted.push(`${indent}- ${key}: ${value}`);
          inListItem = false;
        } else {
          // List item with nested structure
          formatted.push(`${indent}- ${key}:`);
          currentIndent++;
          inListItem = true;
        }
      } else {
        // Simple list item
        formatted.push(`${indent}- ${content}`);
        inListItem = false;
      }
      continue;
    }

    // Handle key-value pairs
    if (trimmed.includes(":") && !trimmed.startsWith(":")) {
      const colonIndex = trimmed.indexOf(":");
      const key = trimmed.substring(0, colonIndex).trim();
      const value = trimmed.substring(colonIndex + 1).trim();

      // Skip if it looks like a URL or time (e.g., http:// or 12:30)
      if (key.match(/^(https?|ftp|file)$/) || key.match(/^\d+$/)) {
        const indent = " ".repeat(currentIndent * indentSize);
        formatted.push(`${indent}${trimmed}`);
        continue;
      }

      // Determine if we need to adjust indent
      // Common Ansible playbook top-level keys (properties of list items)
      const listItemKeys = [
        "hosts",
        "tasks",
        "vars",
        "handlers",
        "roles",
        "gather_facts",
        "become",
        "become_user",
        "name",
      ];

      // If we see a list item key and we're not in a list item context, set indent to 1
      if (listItemKeys.includes(key) && !inListItem) {
        currentIndent = 1; // Properties of list items
      }

      const indent = " ".repeat(currentIndent * indentSize);

      if (value) {
        // Key with value - ensure space after colon
        formatted.push(`${indent}${key}: ${value}`);
        // After a key with value, we might need to reset for next key
        if (listItemKeys.includes(key)) {
          // Stay at list item property level
          currentIndent = 1;
        }
      } else {
        // Key without value (nested structure)
        formatted.push(`${indent}${key}:`);
        currentIndent++;
        inListItem = false;
      }
      continue;
    }

    // Handle continuation lines (multiline strings, etc.)
    if (trimmed && !trimmed.startsWith("-") && !trimmed.includes(":")) {
      const indent = " ".repeat(currentIndent * indentSize);
      formatted.push(`${indent}${trimmed}`);
      continue;
    }

    // Default: preserve with current indentation
    const indent = " ".repeat(currentIndent * indentSize);
    formatted.push(`${indent}${trimmed}`);
  }

  // Ensure file ends with newline
  let result = formatted.join("\n");
  if (!result.endsWith("\n")) {
    result += "\n";
  }

  return result;
}

// Configure YAML/Ansible language features (continued)
export default CodeEditor;
