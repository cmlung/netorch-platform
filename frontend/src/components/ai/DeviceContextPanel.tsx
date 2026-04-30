"use client";

import { useState, useEffect, useMemo } from "react";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useDebounce } from "use-debounce";
import { devicesApi } from "@/lib/api/devices";
import { groupsApi } from "@/lib/api/groups";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Server,
  Users,
  Loader2,
  Search,
  X,
  ChevronRight,
  Terminal,
  CheckCircle2,
} from "lucide-react";

interface Device {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
}

interface Group {
  id: string;
  name: string;
  description?: string;
  device_count: number;
}

export function dedupeGroupsById(groups: Group[]): Group[] {
  const seen = new Set<string>();
  return groups.filter((group) => {
    if (seen.has(group.id)) return false;
    seen.add(group.id);
    return true;
  });
}

interface DeviceContextPanelProps {
  selectedDeviceIds: string[];
  selectedGroupIds: string[];
  onDeviceIdsChange: (ids: string[]) => void;
  onGroupIdsChange: (ids: string[]) => void;
  onLoadContext: () => void;
  isLoadingContext: boolean;
  contextLoaded: boolean;
  loadedDevices?: Device[];
}

const PAGE_SIZE = 50;

export function DeviceContextPanel({
  selectedDeviceIds,
  selectedGroupIds,
  onDeviceIdsChange,
  onGroupIdsChange,
  onLoadContext,
  isLoadingContext,
  contextLoaded,
  loadedDevices = [],
}: DeviceContextPanelProps) {
  const [deviceSearch, setDeviceSearch] = useState("");
  const [groupSearch, setGroupSearch] = useState("");
  const [debouncedDeviceSearch] = useDebounce(deviceSearch, 300);
  const [debouncedGroupSearch] = useDebounce(groupSearch, 300);

  const [deviceCache, setDeviceCache] = useState<Map<string, Device>>(new Map());
  const [groupCache, setGroupCache] = useState<Map<string, Group>>(new Map());

  const {
    data: devicesData,
    isLoading: devicesLoading,
    fetchNextPage: fetchNextDevices,
    hasNextPage: hasNextDevices,
    isFetchingNextPage: isFetchingNextDevices,
  } = useInfiniteQuery({
    queryKey: ["ai-devices-selector", debouncedDeviceSearch],
    queryFn: async ({ pageParam = 1 }) => {
      return devicesApi.list({
        search: debouncedDeviceSearch || undefined,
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
    staleTime: 30000,
  });

  const {
    data: groupsData,
    isLoading: groupsLoading,
    fetchNextPage: fetchNextGroups,
    hasNextPage: hasNextGroups,
    isFetchingNextPage: isFetchingNextGroups,
  } = useInfiniteQuery({
    queryKey: ["ai-groups-selector", debouncedGroupSearch],
    queryFn: async ({ pageParam = 1 }) => {
      return groupsApi.list({
        search: debouncedGroupSearch || undefined,
        page: pageParam,
        page_size: PAGE_SIZE,
      });
    },
    getNextPageParam: (lastPage) => {
      const { page, total_pages } = lastPage;
      return page < total_pages ? page + 1 : undefined;
    },
    initialPageParam: 1,
    staleTime: 30000,
  });

  const allDevices = useMemo(() => {
    if (!devicesData?.pages) return [];
    return devicesData.pages.flatMap((page) => page.data);
  }, [devicesData?.pages]);

  const allGroups = useMemo(() => {
    if (!groupsData?.pages) return [];
    const groups = groupsData.pages.flatMap((page) => page.groups);
    return dedupeGroupsById(groups);
  }, [groupsData?.pages]);

  useEffect(() => {
    if (allDevices.length === 0) return;
    setDeviceCache((prev) => {
      let changed = false;
      const next = new Map(prev);
      allDevices.forEach((device) => {
        const cached = next.get(device.id);
        if (cached !== device) {
          next.set(device.id, device);
          changed = true;
        }
      });
      return changed ? next : prev;
    });
  }, [allDevices]);

  useEffect(() => {
    if (allGroups.length === 0) return;
    setGroupCache((prev) => {
      let changed = false;
      const next = new Map(prev);
      allGroups.forEach((group) => {
        const cached = next.get(group.id);
        if (cached !== group) {
          next.set(group.id, group);
          changed = true;
        }
      });
      return changed ? next : prev;
    });
  }, [allGroups]);

  const selectedDevices = useMemo(() => {
    return selectedDeviceIds
      .map((id) => deviceCache.get(id))
      .filter((d): d is Device => d != null);
  }, [selectedDeviceIds, deviceCache]);

  const selectedGroups = useMemo(() => {
    return selectedGroupIds
      .map((id) => groupCache.get(id))
      .filter((g): g is Group => g != null);
  }, [selectedGroupIds, groupCache]);

  const handleDeviceToggle = (device: Device) => {
    if (selectedDeviceIds.includes(device.id)) {
      onDeviceIdsChange(selectedDeviceIds.filter((id) => id !== device.id));
    } else {
      setDeviceCache((prev) => new Map(prev).set(device.id, device));
      onDeviceIdsChange([...selectedDeviceIds, device.id]);
    }
  };

  const handleGroupToggle = (group: Group) => {
    if (selectedGroupIds.includes(group.id)) {
      onGroupIdsChange(selectedGroupIds.filter((id) => id !== group.id));
    } else {
      setGroupCache((prev) => new Map(prev).set(group.id, group));
      onGroupIdsChange([...selectedGroupIds, group.id]);
    }
  };

  const handleClearAll = () => {
    onDeviceIdsChange([]);
    onGroupIdsChange([]);
  };

  const totalSelected = selectedDeviceIds.length + selectedGroupIds.length;
  const estimatedDeviceCount =
    selectedDevices.length +
    selectedGroups.reduce((sum, g) => sum + g.device_count, 0);

  return (
    <div className="flex flex-col h-full bg-card border-r">
      {/* Header */}
      <div className="p-4 border-b">
        <div className="flex items-center gap-2 mb-2">
          <Terminal className="w-5 h-5 text-primary" />
          <h3 className="font-semibold">Device Context</h3>
        </div>
        <p className="text-xs text-muted-foreground">
          Select devices to load their configurations into the AI context.
        </p>
      </div>

      {/* Selection Tabs */}
      <Tabs defaultValue="devices" className="flex-1 flex flex-col overflow-hidden">
        <TabsList className="mx-4 mt-4 flex-shrink-0">
          <TabsTrigger value="devices" className="flex-1 text-xs">
            <Server className="w-3 h-3 mr-1.5" />
            Devices
          </TabsTrigger>
          <TabsTrigger value="groups" className="flex-1 text-xs">
            <Users className="w-3 h-3 mr-1.5" />
            Groups
          </TabsTrigger>
        </TabsList>

        <TabsContent value="devices" className="flex-1 flex flex-col overflow-hidden m-0 p-4 pt-2 data-[state=inactive]:hidden">
          <div className="relative mb-3 flex-shrink-0">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search devices..."
              value={deviceSearch}
              onChange={(e) => setDeviceSearch(e.target.value)}
              className="pl-9 h-9"
            />
          </div>
          <ScrollArea className="flex-1 -mr-2">
            {devicesLoading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
              </div>
            ) : allDevices.length === 0 ? (
              <div className="py-8 text-center text-xs text-muted-foreground">
                No devices found
              </div>
            ) : (
              <div className="space-y-1 pr-2">
                {allDevices.map((device) => {
                  const isSelected = selectedDeviceIds.includes(device.id);
                  const isLoaded = loadedDevices.some((d) => d.id === device.id);
                  return (
                    <div
                      key={device.id}
                      onClick={() => handleDeviceToggle(device)}
                      className={cn(
                        "flex items-center gap-2 px-2 py-2 rounded-md cursor-pointer",
                        "transition-colors border",
                        isSelected
                          ? "bg-primary/10 border-primary/30"
                          : "hover:bg-accent border-transparent"
                      )}
                    >
                      <Checkbox checked={isSelected} className="pointer-events-none" />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-medium truncate">
                            {device.hostname}
                          </span>
                          {isLoaded && (
                            <CheckCircle2 className="w-3 h-3 text-green-600 dark:text-green-500 flex-shrink-0" />
                          )}
                        </div>
                        <div className="text-[10px] text-muted-foreground font-mono">
                          {device.ip_address}
                          {device.device_type && ` · ${device.device_type}`}
                        </div>
                      </div>
                    </div>
                  );
                })}
                {isFetchingNextDevices && (
                  <div className="flex justify-center py-2">
                    <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                  </div>
                )}
                {hasNextDevices && !isFetchingNextDevices && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => fetchNextDevices()}
                    className="w-full text-xs"
                  >
                    Load more...
                  </Button>
                )}
              </div>
            )}
          </ScrollArea>
        </TabsContent>

        <TabsContent value="groups" className="flex-1 flex flex-col overflow-hidden m-0 p-4 pt-2 data-[state=inactive]:hidden">
          <div className="relative mb-3 flex-shrink-0">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search groups..."
              value={groupSearch}
              onChange={(e) => setGroupSearch(e.target.value)}
              className="pl-9 h-9"
            />
          </div>
          <ScrollArea className="flex-1 -mr-2">
            {groupsLoading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
              </div>
            ) : allGroups.length === 0 ? (
              <div className="py-8 text-center text-xs text-muted-foreground">
                No groups found
              </div>
            ) : (
              <div className="space-y-1 pr-2">
                {allGroups.map((group) => {
                  const isSelected = selectedGroupIds.includes(group.id);
                  return (
                    <div
                      key={group.id}
                      onClick={() => handleGroupToggle(group)}
                      className={cn(
                        "flex items-center gap-2 px-2 py-2 rounded-md cursor-pointer",
                        "transition-colors border",
                        isSelected
                          ? "bg-primary/10 border-primary/30"
                          : "hover:bg-accent border-transparent"
                      )}
                    >
                      <Checkbox checked={isSelected} className="pointer-events-none" />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-medium truncate">
                            {group.name}
                          </span>
                          <Badge variant="secondary" className="text-[10px] h-4">
                            {group.device_count}
                          </Badge>
                        </div>
                        {group.description && (
                          <div className="text-[10px] text-muted-foreground truncate">
                            {group.description}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
                {isFetchingNextGroups && (
                  <div className="flex justify-center py-2">
                    <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
                  </div>
                )}
                {hasNextGroups && !isFetchingNextGroups && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => fetchNextGroups()}
                    className="w-full text-xs"
                  >
                    Load more...
                  </Button>
                )}
              </div>
            )}
          </ScrollArea>
        </TabsContent>
      </Tabs>

      {/* Selected Summary & Actions */}
      <div className="p-4 border-t space-y-3">
        {totalSelected > 0 && (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs text-muted-foreground">Selected:</span>
              <Button
                variant="ghost"
                size="sm"
                onClick={handleClearAll}
                className="h-6 px-2 text-xs"
              >
                Clear
              </Button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {selectedDevices.slice(0, 5).map((d) => (
                <Badge key={d.id} variant="secondary" className="text-[10px] gap-1">
                  <Server className="w-2.5 h-2.5" />
                  {d.hostname}
                  <X
                    className="w-2.5 h-2.5 cursor-pointer hover:text-destructive"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDeviceIdsChange(selectedDeviceIds.filter((id) => id !== d.id));
                    }}
                  />
                </Badge>
              ))}
              {selectedGroups.slice(0, 3).map((g) => (
                <Badge key={g.id} variant="secondary" className="text-[10px] gap-1">
                  <Users className="w-2.5 h-2.5" />
                  {g.name}
                  <X
                    className="w-2.5 h-2.5 cursor-pointer hover:text-destructive"
                    onClick={(e) => {
                      e.stopPropagation();
                      onGroupIdsChange(selectedGroupIds.filter((id) => id !== g.id));
                    }}
                  />
                </Badge>
              ))}
              {(selectedDevices.length > 5 || selectedGroups.length > 3) && (
                <Badge variant="secondary" className="text-[10px]">
                  +{Math.max(0, selectedDevices.length - 5) + Math.max(0, selectedGroups.length - 3)} more
                </Badge>
              )}
            </div>
            <div className="text-[10px] text-muted-foreground">
              ~{estimatedDeviceCount} device configs will be loaded
            </div>
          </div>
        )}

        <Button
          onClick={onLoadContext}
          disabled={totalSelected === 0 || isLoadingContext}
          className="w-full"
        >
          {isLoadingContext ? (
            <>
              <Loader2 className="w-4 h-4 mr-2 animate-spin" />
              Loading Configs...
            </>
          ) : contextLoaded ? (
            <>
              <CheckCircle2 className="w-4 h-4 mr-2" />
              Reload Context
            </>
          ) : (
            <>
              <ChevronRight className="w-4 h-4 mr-2" />
              Load Context
            </>
          )}
        </Button>

        {contextLoaded && (
          <div className="flex items-center gap-2 px-3 py-2 rounded-md bg-green-500/10 border border-green-500/20">
            <CheckCircle2 className="w-4 h-4 text-green-600 dark:text-green-500" />
            <span className="text-xs text-green-700 dark:text-green-400">
              Context loaded. Ready to chat.
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
