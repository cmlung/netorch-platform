export type RiskSeverity = "high" | "medium" | "low";

export interface RiskAnnotationMetadata {
  ruleId: string;
  severity: RiskSeverity;
  label: string;
  description: string;
  category: "security" | "routing" | "availability";
}

export interface PatchRiskAnnotation {
  side: "deletions" | "additions";
  lineNumber: number;
  metadata: RiskAnnotationMetadata;
}

export interface RiskSummary {
  total: number;
  high: number;
  medium: number;
  low: number;
  topFindings: Array<{
    ruleId: string;
    label: string;
    severity: RiskSeverity;
    count: number;
  }>;
}

interface RiskRule {
  id: string;
  severity: RiskSeverity;
  label: string;
  description: string;
  category: RiskAnnotationMetadata["category"];
  pattern: RegExp;
  sides: Array<PatchRiskAnnotation["side"]>;
}

const RISK_RULES: RiskRule[] = [
  {
    id: "permit-any-any",
    severity: "high",
    label: "Permit Any Any",
    description: "ACL contains broad any-any permit.",
    category: "security",
    pattern: /\bpermit\s+ip\s+any\s+any\b/i,
    sides: ["additions"],
  },
  {
    id: "snmp-community",
    severity: "high",
    label: "SNMP Community Exposed",
    description: "SNMP community command detected.",
    category: "security",
    pattern: /^\s*snmp-server\s+community\b/i,
    sides: ["additions"],
  },
  {
    id: "acl-binding-removed",
    severity: "high",
    label: "ACL Binding Removed",
    description: "ACL binding removed from interface.",
    category: "security",
    pattern: /^\s*(ip\s+access-group|ipv6\s+traffic-filter)\b/i,
    sides: ["deletions"],
  },
  {
    id: "acl-binding-disabled",
    severity: "high",
    label: "ACL Binding Disabled",
    description: "ACL binding is disabled with no-command.",
    category: "security",
    pattern: /^\s*no\s+(ip\s+access-group|ipv6\s+traffic-filter)\b/i,
    sides: ["additions"],
  },
  {
    id: "default-route-change",
    severity: "medium",
    label: "Default Route Changed",
    description: "Default route entry changed.",
    category: "routing",
    pattern: /^\s*ip\s+route\s+0\.0\.0\.0\s+0\.0\.0\.0\b/i,
    sides: ["deletions", "additions"],
  },
  {
    id: "interface-shutdown",
    severity: "high",
    label: "Interface Shutdown",
    description: "Shutdown command is present in diff.",
    category: "availability",
    pattern: /^\s*shutdown\s*$/i,
    sides: ["additions"],
  },
  {
    id: "service-telnet-enabled",
    severity: "medium",
    label: "Telnet Enabled",
    description: "Telnet service appears in config changes.",
    category: "security",
    pattern: /^\s*transport\s+input\s+.*\btelnet\b/i,
    sides: ["additions"],
  },
  {
    id: "http-server-enabled",
    severity: "low",
    label: "HTTP Server Enabled",
    description: "Plain HTTP server command detected.",
    category: "security",
    pattern: /^\s*ip\s+http\s+server\b/i,
    sides: ["additions"],
  },
];

const HUNK_HEADER_REGEX = /^@@\s+-(\d+)(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@/;

function severityRank(severity: RiskSeverity): number {
  switch (severity) {
    case "high":
      return 3;
    case "medium":
      return 2;
    case "low":
      return 1;
    default:
      return 0;
  }
}

function buildAnnotation(rule: RiskRule, side: PatchRiskAnnotation["side"], lineNumber: number) {
  return {
    side,
    lineNumber,
    metadata: {
      ruleId: rule.id,
      severity: rule.severity,
      label: rule.label,
      description: rule.description,
      category: rule.category,
    },
  } satisfies PatchRiskAnnotation;
}

function pickHigherSeverity(
  current: PatchRiskAnnotation | undefined,
  next: PatchRiskAnnotation
): PatchRiskAnnotation {
  if (!current) {
    return next;
  }
  return severityRank(next.metadata.severity) > severityRank(current.metadata.severity)
    ? next
    : current;
}

export function extractPatchRiskAnnotations(patch: string): PatchRiskAnnotation[] {
  if (!patch.trim()) {
    return [];
  }

  const deduped = new Map<string, PatchRiskAnnotation>();

  let deletionLine = 0;
  let additionLine = 0;
  let inHunk = false;

  for (const line of patch.split("\n")) {
    const headerMatch = line.match(HUNK_HEADER_REGEX);
    if (headerMatch) {
      deletionLine = Number(headerMatch[1]);
      additionLine = Number(headerMatch[2]);
      inHunk = true;
      continue;
    }

    if (!inHunk || line.startsWith("\\ No newline")) {
      continue;
    }

    if (line.startsWith("-")) {
      const content = line.slice(1);
      for (const rule of RISK_RULES) {
        if (!rule.sides.includes("deletions") || !rule.pattern.test(content)) {
          continue;
        }
        const annotation = buildAnnotation(rule, "deletions", deletionLine);
        const key = `${annotation.side}:${annotation.lineNumber}`;
        deduped.set(key, pickHigherSeverity(deduped.get(key), annotation));
      }
      deletionLine += 1;
      continue;
    }

    if (line.startsWith("+")) {
      const content = line.slice(1);
      for (const rule of RISK_RULES) {
        if (!rule.sides.includes("additions") || !rule.pattern.test(content)) {
          continue;
        }
        const annotation = buildAnnotation(rule, "additions", additionLine);
        const key = `${annotation.side}:${annotation.lineNumber}`;
        deduped.set(key, pickHigherSeverity(deduped.get(key), annotation));
      }
      additionLine += 1;
      continue;
    }

    if (line.startsWith(" ")) {
      deletionLine += 1;
      additionLine += 1;
    }
  }

  return [...deduped.values()].sort((a, b) => {
    if (a.side === b.side) {
      return a.lineNumber - b.lineNumber;
    }
    return a.side === "deletions" ? -1 : 1;
  });
}

export function summarizeRiskAnnotations(
  annotations: PatchRiskAnnotation[]
): RiskSummary {
  const summary: RiskSummary = {
    total: annotations.length,
    high: 0,
    medium: 0,
    low: 0,
    topFindings: [],
  };

  const findingCount = new Map<
    string,
    { ruleId: string; label: string; severity: RiskSeverity; count: number }
  >();

  for (const annotation of annotations) {
    const severity = annotation.metadata.severity;
    summary[severity] += 1;

    const ruleId = annotation.metadata.ruleId;
    const current = findingCount.get(ruleId);
    if (current) {
      current.count += 1;
      continue;
    }

    findingCount.set(ruleId, {
      ruleId,
      label: annotation.metadata.label,
      severity,
      count: 1,
    });
  }

  summary.topFindings = [...findingCount.values()]
    .sort((a, b) => {
      const severityDiff = severityRank(b.severity) - severityRank(a.severity);
      if (severityDiff !== 0) {
        return severityDiff;
      }
      return b.count - a.count;
    })
    .slice(0, 5);

  return summary;
}
