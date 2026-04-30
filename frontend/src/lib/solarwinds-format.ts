import { SolarWindsSyncSummary } from "./api/solarwinds";

/**
 * 計算單一來源的設備總數
 */
export function getDeviceCount(summary: SolarWindsSyncSummary): number {
  return (
    summary.devices_created +
    summary.devices_updated +
    summary.devices_unchanged
  );
}

/**
 * 格式化單一來源的同步摘要
 * @param summary - 同步摘要
 * @param includeDeviceCount - 是否在開頭顯示設備總數
 */
export function formatSingleSummary(
  summary: SolarWindsSyncSummary,
  includeDeviceCount = true
): string {
  const deviceCount = getDeviceCount(summary);
  const parts: string[] = [];

  if (includeDeviceCount) {
    parts.push(`${deviceCount} devices`);
  }
  if (summary.devices_created > 0) {
    parts.push(`${summary.devices_created} created`);
  }
  if (summary.devices_updated > 0) {
    parts.push(`${summary.devices_updated} updated`);
  }
  if (summary.devices_removed > 0) {
    parts.push(`${summary.devices_removed} removed`);
  }
  if (summary.groups_created > 0) {
    parts.push(`${summary.groups_created} groups created`);
  }
  if (summary.groups_updated > 0) {
    parts.push(`${summary.groups_updated} groups updated`);
  }

  // 如果沒有任何變更，顯示 unchanged 數量
  const hasChanges = parts.length > (includeDeviceCount ? 1 : 0);
  if (!hasChanges) {
    parts.push(`${summary.devices_unchanged} unchanged`);
  }

  return parts.join(" • ");
}

/**
 * 從 payload 中提取同步摘要陣列
 */
export function extractSummaries(
  payload?: Record<string, unknown> | null
): SolarWindsSyncSummary[] {
  if (!payload) return [];

  const typed = payload as {
    summary?: SolarWindsSyncSummary;
    summaries?: SolarWindsSyncSummary[];
  };

  return typed.summary ? [typed.summary] : typed.summaries || [];
}

/**
 * 格式化完整的同步結果（用於 Dashboard 顯示）
 * 輸出格式：source-a: 850 devices • 3 updated | source-b: 320 devices | Total: 1170 devices
 */
export function formatSyncResult(
  payload?: Record<string, unknown> | null
): string {
  const summaries = extractSummaries(payload);

  if (summaries.length === 0) return "No changes";

  const grandTotal = summaries.reduce((acc, s) => acc + getDeviceCount(s), 0);

  if (summaries.length === 1) {
    const result = formatSingleSummary(summaries[0], false);
    return `${result} • Total: ${grandTotal} devices`;
  }

  const perSource = summaries
    .map((s) => `${s.source_id}: ${formatSingleSummary(s, true)}`)
    .join(" | ");

  return `${perSource} | Total: ${grandTotal} devices`;
}

/**
 * 格式化同步結果用於 Toast 通知（多行顯示）
 * 輸出格式：
 * source-a: 850 devices • 3 updated
 * source-b: 320 devices • 1 created
 */
export function formatSyncResultForToast(
  summaries: SolarWindsSyncSummary[]
): string {
  if (summaries.length === 0) return "Sync completed successfully";

  return summaries
    .map((s) => `${s.source_id}: ${formatSingleSummary(s, true)}`)
    .join("\n");
}
