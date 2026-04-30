"use client";

import { useMemo } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useDebounce } from "use-debounce";
import { devicesApi } from "@/lib/api/devices";
import { groupsApi } from "@/lib/api/groups";

const PAGE_SIZE = 100;

interface UseTargetSelectorDataArgs {
  open: boolean;
  deviceSearch: string;
  groupSearch: string;
  selectedDeviceTypes: string[];
}

export function useTargetSelectorData({
  open,
  deviceSearch,
  groupSearch,
  selectedDeviceTypes,
}: UseTargetSelectorDataArgs) {
  // Canonicalize selectedDeviceTypes (dedup + sort)
  const normalizedDeviceTypes = useMemo(
    () => Array.from(new Set(selectedDeviceTypes)).sort(),
    [selectedDeviceTypes]
  );

  // Static device types query - safe to cache regardless of popover state
  const { data: deviceTypes = [] } = useQuery({
    queryKey: ["device-types"],
    queryFn: () => devicesApi.getDeviceTypes(),
    staleTime: 5 * 60 * 1000,
  });

  const [debouncedDeviceSearch] = useDebounce(deviceSearch, 300);
  const [debouncedGroupSearch] = useDebounce(groupSearch, 300);
  const [debouncedDeviceTypes] = useDebounce(normalizedDeviceTypes, 300);

  // Devices infinite query
  const {
    data: devicesData,
    isLoading: devicesLoading,
    fetchNextPage: fetchNextDevices,
    hasNextPage: hasNextDevices,
    isFetchingNextPage: isFetchingNextDevices,
  } = useInfiniteQuery({
    queryKey: ["devices-selector", debouncedDeviceSearch, debouncedDeviceTypes],
    queryFn: async ({ pageParam = 1 }) => {
      return devicesApi.list({
        search: debouncedDeviceSearch || undefined,
        device_types: debouncedDeviceTypes.length > 0 ? debouncedDeviceTypes : undefined,
        page: pageParam,
        page_size: PAGE_SIZE,
        is_active: true,
      });
    },
    getNextPageParam: (lastPage) => {
      const { page, total_pages } = lastPage.pagination;
      return page < total_pages ? page + 1 : undefined;
    },
    initialPageParam: 1,
    enabled: open,
    staleTime: 30000,
  });

  // Groups infinite query
  const {
    data: groupsData,
    isLoading: groupsLoading,
    fetchNextPage: fetchNextGroups,
    hasNextPage: hasNextGroups,
    isFetchingNextPage: isFetchingNextGroups,
  } = useInfiniteQuery({
    queryKey: ["groups-selector", debouncedGroupSearch, debouncedDeviceTypes],
    queryFn: async ({ pageParam = 1 }) => {
      return groupsApi.list({
        search: debouncedGroupSearch || undefined,
        device_types: debouncedDeviceTypes.length > 0 ? debouncedDeviceTypes : undefined,
        page: pageParam,
        page_size: PAGE_SIZE,
      });
    },
    getNextPageParam: (lastPage) => {
      const { page, total_pages } = lastPage;
      return page < total_pages ? page + 1 : undefined;
    },
    initialPageParam: 1,
    enabled: open,
    staleTime: 30000,
  });

  // Unfiltered group total - for "X of Y" summary
  const { data: groupsUnfilteredMeta } = useQuery({
    queryKey: ["groups-selector-unfiltered-total"],
    queryFn: async () => {
      const result = await groupsApi.list({ page: 1, page_size: 1 });
      return { total: result.total };
    },
    enabled: open && debouncedDeviceTypes.length > 0,
    staleTime: 60000,
  });

  return {
    normalizedDeviceTypes,
    debouncedDeviceTypes,
    deviceTypes,
    devicesData,
    devicesLoading,
    fetchNextDevices,
    hasNextDevices,
    isFetchingNextDevices,
    groupsData,
    groupsLoading,
    fetchNextGroups,
    hasNextGroups,
    isFetchingNextGroups,
    groupsUnfilteredTotal: groupsUnfilteredMeta?.total ?? 0,
  };
}
