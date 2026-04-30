import { useRef, useState } from "react";
import type { editor } from "monaco-editor";
import type { Monaco } from "@monaco-editor/react";

export interface EditorError {
  line: number;
  column: number;
  message: string;
  severity: "error" | "warning" | "info";
}

export interface UseEditorFeaturesOptions {
  language: string;
  enableValidation?: boolean;
  enableAutocomplete?: boolean;
  customValidation?: (value: string) => EditorError[];
}

export function useEditorFeatures(options: UseEditorFeaturesOptions) {
  const {
    enableValidation = true,
    enableAutocomplete = true,
    customValidation,
  } = options;

  const [errors, setErrors] = useState<EditorError[]>([]);
  const monacoRef = useRef<Monaco | null>(null);
  const editorRef = useRef<editor.IStandaloneCodeEditor | null>(null);

  // Initialize Monaco features
  const initializeFeatures = (
    monaco: Monaco,
    editorInstance: editor.IStandaloneCodeEditor
  ) => {
    monacoRef.current = monaco;
    editorRef.current = editorInstance;

    // Set up validation
    if (enableValidation) {
      setupValidation(monaco, editorInstance);
    }

    // Set up autocomplete
    if (enableAutocomplete) {
      setupAutocomplete();
    }
  };

  // Setup validation
  const setupValidation = (
    monaco: Monaco,
    editorInstance: editor.IStandaloneCodeEditor
  ) => {
    const model = editorInstance.getModel();
    if (!model) return;

    // Listen for marker changes
    monaco.editor.onDidChangeMarkers(() => {
      const markers = monaco.editor.getModelMarkers({ resource: model.uri });
      const editorErrors: EditorError[] = markers.map(
        (marker: editor.IMarker) => ({
          line: marker.startLineNumber,
          column: marker.startColumn,
          message: marker.message,
          severity:
            marker.severity === monaco.MarkerSeverity.Error
              ? "error"
              : marker.severity === monaco.MarkerSeverity.Warning
                ? "warning"
                : "info",
        })
      );
      setErrors(editorErrors);
    });

    // Custom validation
    if (customValidation) {
      const validateContent = () => {
        const value = model.getValue();
        const customErrors = customValidation(value);

        // Convert custom errors to Monaco markers
        const markers: editor.IMarkerData[] = customErrors.map((error) => ({
          startLineNumber: error.line,
          startColumn: error.column,
          endLineNumber: error.line,
          endColumn: error.column + 1,
          message: error.message,
          severity:
            error.severity === "error"
              ? monaco.MarkerSeverity.Error
              : error.severity === "warning"
                ? monaco.MarkerSeverity.Warning
                : monaco.MarkerSeverity.Info,
        }));

        monaco.editor.setModelMarkers(model, "custom", markers);
      };

      // Validate on content change
      model.onDidChangeContent(() => {
        validateContent();
      });

      // Initial validation
      validateContent();
    }
  };

  // Setup autocomplete
  const setupAutocomplete = () => {
    // All language-specific autocomplete is now handled in CodeEditor.tsx
    // This keeps the configuration centralized and avoids duplicate providers
  };

  // Clear errors
  const clearErrors = () => {
    setErrors([]);
    if (monacoRef.current && editorRef.current) {
      const model = editorRef.current.getModel();
      if (model) {
        monacoRef.current.editor.setModelMarkers(model, "custom", []);
      }
    }
  };

  // Format document
  const formatDocument = async () => {
    if (editorRef.current) {
      await editorRef.current.getAction("editor.action.formatDocument")?.run();
    }
  };

  // Get current value
  const getValue = () => {
    return editorRef.current?.getValue() || "";
  };

  // Set value
  const setValue = (value: string) => {
    editorRef.current?.setValue(value);
  };

  return {
    initializeFeatures,
    errors,
    clearErrors,
    formatDocument,
    getValue,
    setValue,
  };
}
