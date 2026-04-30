import { useEffect } from "react";
import { clampPage } from "@/lib/pagination";

/**
 * Auto-correct page when it exceeds totalPages (e.g. after deletion).
 * No-op while totalPages is undefined (loading).
 * Resets to page 1 when totalPages is 0 (empty result) and page > 1.
 */
export function usePageOverflowCorrection(
  page: number | undefined,
  totalPages: number | undefined,
  onPageChange: (page: number) => void,
) {
  useEffect(() => {
    if (page == null) return;
    const clamped = clampPage(page, totalPages);
    if (clamped !== page) {
      onPageChange(clamped);
    }
  }, [page, totalPages, onPageChange]);
}
