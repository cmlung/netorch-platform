"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { tasksApi } from "@/lib/api/tasks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChevronDown, ChevronRight, Loader2 } from "lucide-react";

interface ResolvedDevicesPreviewProps {
  deviceIds: string[];
  groupIds: string[];
  deviceTypes: string[];
}

const PREVIEW_PAGE_SIZE = 50;
const MAX_PAGES = 20;

export function ResolvedDevicesPreview({
  deviceIds,
  groupIds,
  deviceTypes,
}: ResolvedDevicesPreviewProps) {
  // Canonicalize inputs for stable query keys
  const normalizedDeviceIds = useMemo(
    () => Array.from(new Set(deviceIds)).sort(),
    [deviceIds]
  );
  const normalizedGroupIds = useMemo(
    () => Array.from(new Set(groupIds)).sort(),
    [groupIds]
  );
  const normalizedDeviceTypes = useMemo(
    () => Array.from(new Set(deviceTypes)).sort(),
    [deviceTypes]
  );
  const [expanded, setExpanded] = useState(false);

  const hasTargets = normalizedDeviceIds.length > 0 || normalizedGroupIds.length > 0;
  const dtParam = normalizedDeviceTypes.length > 0 ? normalizedDeviceTypes : undefined;

  // Summary query — always runs when targets exist (lightweight, no device list)
  const { data: summary } = useQuery({
    queryKey: ["resolve-preview-summary", normalizedDeviceIds, normalizedGroupIds, normalizedDeviceTypes],
    queryFn: () =>
      tasksApi.resolvePreview({
        device_ids: normalizedDeviceIds,
        group_ids: normalizedGroupIds,
        device_types: dtParam,
        include_devices: false,
      }),
    enabled: hasTargets,
    staleTime: 10_000,
  });

  // Details query — selection in queryKey so different inputs = different cache.
  // enabled: expanded — only fetches when user expands (lazy-load).
  const {
    data,
    isLoading,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["resolve-preview-details", normalizedDeviceIds, normalizedGroupIds, normalizedDeviceTypes],
    queryFn: async ({ pageParam = 1 }) =>
      tasksApi.resolvePreview({
        device_ids: normalizedDeviceIds,
        group_ids: normalizedGroupIds,
        device_types: dtParam,
        include_devices: true,
        page: pageParam,
        page_size: PREVIEW_PAGE_SIZE,
      }),
    getNextPageParam: (lastPage, allPages) => {
      const loaded = allPages.length * PREVIEW_PAGE_SIZE;
      if (loaded >= lastPage.total || allPages.length >= MAX_PAGES) return undefined;
      return allPages.length + 1;
    },
    initialPageParam: 1,
    enabled: expanded && hasTargets,
    staleTime: 30_000,
  });

  if (!hasTargets) return null;

  const allDevices = data?.pages.flatMap(p => p.devices) ?? [];
  const total = expanded
    ? (data?.pages[0]?.total ?? summary?.total ?? 0)
    : (summary?.total ?? 0);
  const breakdown = expanded
    ? (data?.pages[0]?.vendor_breakdown ?? summary?.vendor_breakdown ?? {})
    : (summary?.vendor_breakdown ?? {});
  const remaining = total - allDevices.length;

  return (
    <div className="mt-3 border rounded-md">
      <button
        type="button"
        className="w-full flex items-center gap-2 px-3 py-2 text-sm hover:bg-muted/50"
        onClick={() => setExpanded(!expanded)}
      >
        {expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        <span className="font-medium">Resolved Devices Preview</span>
        {total > 0 && <Badge variant="secondary" className="text-xs">{total} devices</Badge>}
        {!expanded && !summary && (
          <span className="text-xs text-muted-foreground">Click to expand</span>
        )}
      </button>

      {expanded && (
        <div className="px-3 pb-3">
          {isLoading ? (
            <div className="flex items-center gap-2 py-4 justify-center text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading...
            </div>
          ) : (
            <>
              {/* Vendor breakdown */}
              {Object.keys(breakdown).length > 0 && (
                <div className="flex gap-2 mb-2">
                  {Object.entries(breakdown).map(([type, count]) => (
                    <Badge key={type} variant="outline" className="text-xs">
                      {type}: {count}
                    </Badge>
                  ))}
                </div>
              )}

              {/* Device table */}
              <div className="max-h-64 overflow-y-auto">
                <table className="w-full text-xs">
                  <thead className="sticky top-0 bg-background">
                    <tr className="border-b">
                      <th className="text-left py-1 px-2">Hostname</th>
                      <th className="text-left py-1 px-2">IP Address</th>
                      <th className="text-left py-1 px-2">Type</th>
                      <th className="text-left py-1 px-2">Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {allDevices.map((device, idx) => (
                      <tr key={`${device.id}-${device.source}-${idx}`} className="border-b last:border-0">
                        <td className="py-1 px-2 font-mono">{device.hostname}</td>
                        <td className="py-1 px-2 font-mono">{device.ip_address}</td>
                        <td className="py-1 px-2">{device.device_type}</td>
                        <td className="py-1 px-2 text-muted-foreground">{device.source}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Load more / remaining count */}
              {remaining > 0 && (
                <div className="mt-2 flex items-center gap-2">
                  <span className="text-xs text-muted-foreground">
                    ... and {remaining} more devices
                  </span>
                  {hasNextPage && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-6 text-xs"
                      onClick={() => fetchNextPage()}
                      disabled={isFetchingNextPage}
                    >
                      {isFetchingNextPage ? <Loader2 className="h-3 w-3 animate-spin" /> : "Load more"}
                    </Button>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
