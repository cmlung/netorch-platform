import axios from "axios";

interface ScriptValidationViolation {
  type: string;
  name: string;
  line?: number;
  reason?: string;
}

interface ScriptValidationDetail {
  message: string;
  violations: ScriptValidationViolation[];
}

interface ScriptValidationToastContent {
  title: string;
  descriptionLines: string[];
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null;

const isScriptValidationViolation = (
  value: unknown
): value is ScriptValidationViolation => {
  if (!isRecord(value)) {
    return false;
  }

  return typeof value.type === "string" && typeof value.name === "string";
};

const isScriptValidationDetail = (value: unknown): value is ScriptValidationDetail => {
  if (!isRecord(value) || typeof value.message !== "string" || !Array.isArray(value.violations)) {
    return false;
  }

  return value.violations.every(isScriptValidationViolation);
};

const getViolationLabel = (type: string) => {
  switch (type) {
    case "import":
    case "from_import":
      return "package";
    case "builtin":
      return "function";
    case "attribute":
      return "method";
    case "syntax_error":
      return "syntax error";
    default:
      return "Python usage";
  }
};

const formatViolationLine = (violation: ScriptValidationViolation) => {
  const label = getViolationLabel(violation.type);
  const lineSuffix = violation.line ? ` on line ${violation.line}` : "";
  const reasonSuffix = violation.reason ? ` Reason: ${violation.reason}` : "";

  if (violation.type === "syntax_error") {
    return `Python syntax error${lineSuffix}.${reasonSuffix}`.trim();
  }

  return `Forbidden ${label} "${violation.name}"${lineSuffix}.${reasonSuffix}`;
};

export const getScriptValidationToastContent = (
  error: unknown
): ScriptValidationToastContent | null => {
  if (!axios.isAxiosError(error)) {
    return null;
  }

  const detail = error.response?.data?.detail;
  if (!isScriptValidationDetail(detail)) {
    return null;
  }

  return {
    title: detail.message,
    descriptionLines: detail.violations.map(formatViolationLine),
  };
};
