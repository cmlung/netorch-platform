export const PAGE_SIZE_OPTIONS = [20, 50, 100, 200] as const;

/**
 * Read persisted page size from localStorage.
 * Returns `fallback` when running on the server, when nothing is stored,
 * or when the stored value is not in `options`.
 */
export function getStoredPageSize(
  storageKey: string,
  options: readonly number[] = PAGE_SIZE_OPTIONS,
  fallback: number = 20,
): number {
  if (typeof window === "undefined") return fallback;
  const stored = localStorage.getItem(storageKey);
  if (!stored) return fallback;
  const parsed = Number(stored);
  return options.includes(parsed) ? parsed : fallback;
}

export function setStoredPageSize(storageKey: string, size: number): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(storageKey, String(size));
}

/**
 * Clamp page to valid range.
 * - `undefined` (loading/unknown) → no correction
 * - `0` (empty result set) → reset to page 1
 * - positive → clamp to [1, totalPages]
 */
export function clampPage(page: number, totalPages?: number): number {
  if (totalPages == null) return page;
  if (totalPages < 1) return 1;
  return Math.min(page, totalPages);
}
