interface BackupCounts {
  total: number;
  success: number;
  failed: number;
  pending?: number;
}

/**
 * Format in-flight batch backup progress for toast description.
 * e.g. "2847 / 4699 completed" or "2847 / 4699 completed • 3 failed"
 */
export function formatBackupProgress(counts: BackupCounts): string {
  const { total, success, failed } = counts;
  const completed = success + failed;
  const parts: string[] = [`${completed} / ${total} completed`];
  if (failed > 0) parts.push(`${failed} failed`);
  return parts.join(' • ');
}

/**
 * Format batch backup result for toast description.
 */
export function formatBackupResult(counts: BackupCounts): string {
  const { total, success, failed, pending } = counts;

  if (total === 0) return 'No devices to backup';

  const parts: string[] = [`${total} devices`];

  if (success > 0) parts.push(`${success} succeeded`);
  if (failed > 0) parts.push(`${failed} failed`);
  if (pending && pending > 0) parts.push(`${pending} timed out`);

  return parts.join(' • ');
}
