import type { Execution } from "./execution";

export interface ExecutionSiteGroup {
  siteId: string;
  devices: Execution[];
}

export interface ExecutionRegionGroup {
  region: string;
  sites: ExecutionSiteGroup[];
}

const DEFAULT_GROUP = "Unassigned";

const normalizeGroupValue = (value?: string | null): string => {
  const trimmed = value?.trim();
  return trimmed && trimmed.length > 0 ? trimmed : DEFAULT_GROUP;
};

export const groupExecutionsByRegionSite = (
  executions: Execution[]
): ExecutionRegionGroup[] => {
  const regionMap = new Map<string, Map<string, Execution[]>>();

  for (const execution of executions) {
    const region = normalizeGroupValue(execution.device?.region ?? null);
    const siteId = normalizeGroupValue(execution.device?.site_id ?? null);

    if (!regionMap.has(region)) {
      regionMap.set(region, new Map());
    }

    const siteMap = regionMap.get(region)!;
    if (!siteMap.has(siteId)) {
      siteMap.set(siteId, []);
    }

    siteMap.get(siteId)!.push(execution);
  }

  return Array.from(regionMap.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([region, siteMap]) => ({
      region,
      sites: Array.from(siteMap.entries())
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([siteId, devices]) => ({
          siteId,
          devices,
        })),
    }));
};
