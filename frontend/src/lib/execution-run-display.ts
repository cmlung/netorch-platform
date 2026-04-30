import type { ExecutionRun } from "@/types/execution-run";

type TargetSnapshot = Record<string, unknown> | null | undefined;

const normalizeStringList = (value: unknown): string[] => {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => {
      if (typeof item === "string") return item.trim();
      if (item && typeof item === "object" && "name" in item) {
        const name = (item as { name?: string }).name;
        return name ? name.trim() : "";
      }
      return String(item ?? "").trim();
    })
    .filter(Boolean);
};

const formatList = (items: string[], maxItems = 1): string => {
  if (items.length === 0) return "";
  if (items.length <= maxItems) return items.join(", ");
  return `${items.slice(0, maxItems).join(", ")} +${items.length - maxItems}`;
};

const getSnapshotList = (snapshot: TargetSnapshot, key: string): string[] => {
  if (!snapshot || typeof snapshot !== "object") return [];
  return normalizeStringList((snapshot as Record<string, unknown>)[key]);
};

const getSnapshotCount = (snapshot: TargetSnapshot, key: string): number | null => {
  if (!snapshot || typeof snapshot !== "object") return null;
  const value = (snapshot as Record<string, unknown>)[key];
  return typeof value === "number" ? value : null;
};

export const formatRunScopeSummary = (
  run: Pick<ExecutionRun, "target_total" | "target_snapshot">
): string => {
  const snapshot = run.target_snapshot;
  const regions = getSnapshotList(snapshot, "regions");
  const siteIds = getSnapshotList(snapshot, "site_ids");
  const sites = siteIds.length > 0 ? siteIds : getSnapshotList(snapshot, "sites");
  const groups = getSnapshotList(snapshot, "groups");
  const deviceCount = getSnapshotCount(snapshot, "device_count");

  const parts: string[] = [];
  if (regions.length > 0) {
    parts.push(`Regions: ${formatList(regions)}`);
  }
  if (sites.length > 0) {
    parts.push(`Sites: ${formatList(sites)}`);
  }
  if (groups.length > 0) {
    parts.push(`Groups: ${formatList(groups)}`);
  }

  const totalTargets = deviceCount ?? run.target_total ?? 0;

  parts.push(`Targets: ${totalTargets}`);

  return parts.join(" • ");
};
