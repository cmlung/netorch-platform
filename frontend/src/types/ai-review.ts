/**
 * AI Review types
 *
 * 定義 AI Review 功能的型別
 */

export type AIReviewVerdict = "PASS" | "PARTIAL" | "FAIL";
export type AIReviewSeverity = "critical" | "warning" | "info";
export type AIReviewDeviceStatus = "success" | "failed" | "warning";

export interface AIReviewSummary {
  verdict: AIReviewVerdict;
  confidence: number;
  total_devices: number;
  successful: number;
  failed: number;
  warnings: number;
  avg_execution_time: number | null;
}

export interface ChangesOverview {
  script_purpose: string;
  expected_changes: string[];
  common_patterns: string[];
  unexpected_changes: string[];
  ignored_patterns: string[];
}

export interface DeviceResult {
  hostname: string;
  ip_address: string | null;
  vendor: string | null;
  status: AIReviewDeviceStatus;
  diff_summary: string;
  changes_validated: boolean;
  issues: string[];
  failure_reason: string | null;
  warning_reason: string | null;
}

export interface Recommendation {
  severity: AIReviewSeverity;
  category: string;
  message: string;
  affected_devices: string[];
}

export interface AIReviewMetadata {
  generated_at: string;
  model_used: string;
  tokens_used: number;
  review_duration_ms: number;
}

export interface AIReviewReport {
  summary: AIReviewSummary;
  changes_overview: ChangesOverview;
  device_results: {
    successful: DeviceResult[];
    failed: DeviceResult[];
    warnings: DeviceResult[];
  };
  recommendations: Recommendation[];
  metadata: AIReviewMetadata;
}

export interface AIReviewResponse {
  success: boolean;
  report: AIReviewReport | null;
  message: string | null;
}
