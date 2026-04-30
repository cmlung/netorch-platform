"use client";

import { useState, useEffect, useMemo, useCallback, useRef } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ChevronDown, X, Server, Users, Loader2, Search } from "lucide-react";
import { useTargetSelectorData } from "./useTargetSelectorData";
import { ResolvedDevicesPreview } from "./ResolvedDevicesPreview";

// Types for cached items
interface CachedDevice {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
}

interface CachedGroup {
  id: string;
  name: string;
  description?: string;
  device_count: number;
}

interface TargetSelectorProps {
  selectedDeviceIds: string[];
  selectedGroupIds: string[];
  onDeviceIdsChange: (ids: string[]) => void;
  onGroupIdsChange: (ids: string[]) => void;
  preselectedDevices?: CachedDevice[];
  preselectedGroups?: { id: string; name: string; description?: string; device_count?: number }[];
  // Device type filter
  selectedDeviceTypes?: string[];
  onDeviceTypesChange?: (types: string[]) => void;
}

export function TargetSelector({
  selectedDeviceIds,
  selectedGroupIds,
  onDeviceIdsChange,
  onGroupIdsChange,
  preselectedDevices = [],
  preselectedGroups = [],
  selectedDeviceTypes = [],
  onDeviceTypesChange,
}: TargetSelectorProps) {
  const [open, setOpen] = useState(false);
  const [deviceSearch, setDeviceSearch] = useState("");
  const [groupSearch, setGroupSearch] = useState("");

  const devicesScrollRef = useRef<HTMLDivElement>(null);
  const groupsScrollRef = useRef<HTMLDivElement>(null);

  // Use data hook for queries
  const {
    normalizedDeviceTypes,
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
    groupsUnfilteredTotal,
  } = useTargetSelectorData({
    open,
    deviceSearch,
    groupSearch,
    selectedDeviceTypes,
  });

  // === Cache for selected items ===
  const [selectedDevicesCache, setSelectedDevicesCache] = useState<Map<string, CachedDevice>>(() => {
    const initial = new Map<string, CachedDevice>();
    preselectedDevices.forEach((d) => initial.set(d.id, d));
    return initial;
  });

  const [selectedGroupsCache, setSelectedGroupsCache] = useState<Map<string, CachedGroup>>(() => {
    const initial = new Map<string, CachedGroup>();
    preselectedGroups.forEach((g) => initial.set(g.id, {
      id: g.id,
      name: g.name,
      description: g.description,
      device_count: g.device_count ?? 0,
    }));
    return initial;
  });

  // Update cache when preselected items change
  useEffect(() => {
    if (preselectedDevices.length > 0) {
      setSelectedDevicesCache((prev) => {
        const next = new Map(prev);
        preselectedDevices.forEach((d) => {
          if (!next.has(d.id)) {
            next.set(d.id, d);
          }
        });
        return next;
      });
    }
  }, [preselectedDevices]);

  useEffect(() => {
    if (preselectedGroups.length > 0) {
      setSelectedGroupsCache((prev) => {
        const next = new Map(prev);
        preselectedGroups.forEach((g) => {
          if (!next.has(g.id)) {
            next.set(g.id, {
              id: g.id,
              name: g.name,
              description: g.description,
              device_count: g.device_count ?? 0,
            });
          }
        });
        return next;
      });
    }
  }, [preselectedGroups]);

  // Flatten paginated devices
  const allDevices = useMemo(() => {
    if (!devicesData?.pages) return [];
    return devicesData.pages.flatMap((page) => page.data);
  }, [devicesData?.pages]);

  // Flatten paginated groups
  const allGroups = useMemo(() => {
    if (!groupsData?.pages) return [];
    return groupsData.pages.flatMap((page) => page.groups);
  }, [groupsData?.pages]);

  // Get total counts
  const devicesTotalCount = devicesData?.pages?.[0]?.pagination?.total ?? 0;
  const groupsTotalCount = groupsData?.pages?.[0]?.total ?? 0;

  // Combine fetched devices with preselected ones for display
  const devicesForList = useMemo(() => {
    const missingPreselected = preselectedDevices.filter(
      (pd) => !allDevices.some((d) => d.id === pd.id)
    );
    return [...allDevices, ...missingPreselected];
  }, [allDevices, preselectedDevices]);

  const groupsForList = useMemo(() => {
    const missingPreselected = preselectedGroups.filter(
      (pg) => !allGroups.some((g) => g.id === pg.id)
    );
    return [...allGroups, ...missingPreselected];
  }, [allGroups, preselectedGroups]);

  // Selected items derived from cache
  const selectedDevices = useMemo(() => {
    return selectedDeviceIds
      .map((id) => selectedDevicesCache.get(id))
      .filter((d): d is CachedDevice => d != null);
  }, [selectedDeviceIds, selectedDevicesCache]);

  const selectedGroups = useMemo(() => {
    return selectedGroupIds
      .map((id) => selectedGroupsCache.get(id))
      .filter((g): g is CachedGroup => g != null);
  }, [selectedGroupIds, selectedGroupsCache]);

  // Handle scroll for infinite loading
  const handleDevicesScroll = useCallback(() => {
    const container = devicesScrollRef.current;
    if (!container || isFetchingNextDevices || !hasNextDevices) return;

    const { scrollTop, scrollHeight, clientHeight } = container;
    if (scrollTop + clientHeight >= scrollHeight * 0.8) {
      fetchNextDevices();
    }
  }, [fetchNextDevices, hasNextDevices, isFetchingNextDevices]);

  const handleGroupsScroll = useCallback(() => {
    const container = groupsScrollRef.current;
    if (!container || isFetchingNextGroups || !hasNextGroups) return;

    const { scrollTop, scrollHeight, clientHeight } = container;
    if (scrollTop + clientHeight >= scrollHeight * 0.8) {
      fetchNextGroups();
    }
  }, [fetchNextGroups, hasNextGroups, isFetchingNextGroups]);

  // Device type toggle handler
  const handleDeviceTypeToggle = useCallback((type: string) => {
    if (!onDeviceTypesChange) return;
    const updated = selectedDeviceTypes.includes(type)
      ? selectedDeviceTypes.filter(t => t !== type)
      : [...selectedDeviceTypes, type];
    onDeviceTypesChange(updated);
  }, [selectedDeviceTypes, onDeviceTypesChange]);

  // Toggle handlers that update both ids and cache
  const handleDeviceToggle = (deviceId: string) => {
    const isCurrentlySelected = selectedDeviceIds.includes(deviceId);

    if (!isCurrentlySelected) {
      const device = allDevices.find((d) => d.id === deviceId)
        ?? preselectedDevices.find((d) => d.id === deviceId);
      if (device) {
        setSelectedDevicesCache((prev) => {
          const next = new Map(prev);
          next.set(deviceId, {
            id: device.id,
            hostname: device.hostname,
            ip_address: device.ip_address,
            device_type: device.device_type,
          });
          return next;
        });
      }
      onDeviceIdsChange([...selectedDeviceIds, deviceId]);
    } else {
      onDeviceIdsChange(selectedDeviceIds.filter((id) => id !== deviceId));
    }
  };

  const handleGroupToggle = (groupId: string) => {
    const isCurrentlySelected = selectedGroupIds.includes(groupId);

    if (!isCurrentlySelected) {
      const group = allGroups.find((g) => g.id === groupId)
        ?? preselectedGroups.find((g) => g.id === groupId);
      if (group) {
        setSelectedGroupsCache((prev) => {
          const next = new Map(prev);
          next.set(groupId, {
            id: group.id,
            name: group.name,
            description: group.description,
            device_count: group.device_count ?? 0,
          });
          return next;
        });
      }
      onGroupIdsChange([...selectedGroupIds, groupId]);
    } else {
      onGroupIdsChange(selectedGroupIds.filter((id) => id !== groupId));
    }
  };

  const handleRemoveDevice = (deviceId: string) => {
    onDeviceIdsChange(selectedDeviceIds.filter((id) => id !== deviceId));
  };

  const handleRemoveGroup = (groupId: string) => {
    onGroupIdsChange(selectedGroupIds.filter((id) => id !== groupId));
  };

  const handleClearAll = () => {
    onDeviceIdsChange([]);
    onGroupIdsChange([]);
  };

  // Reset search when popover closes
  useEffect(() => {
    if (!open) {
      setDeviceSearch("");
      setGroupSearch("");
    }
  }, [open]);

  // Calculate totals
  const directDeviceCount = selectedDevices.length;
  const groupDeviceCount = selectedGroups.reduce((sum, g) => sum + g.device_count, 0);
  const totalDeviceCount = directDeviceCount + groupDeviceCount;

  return (
    <div className="space-y-2">
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            variant="outline"
            role="combobox"
            aria-expanded={open}
            className="w-full justify-between"
          >
            <span className="truncate">
              {selectedDevices.length === 0 && selectedGroups.length === 0
                ? "Select devices or groups..."
                : `${selectedDevices.length} devices, ${selectedGroups.length} groups selected`}
            </span>
            <ChevronDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-[500px] p-0" align="start" onWheel={(e) => e.stopPropagation()}>
          {/* Device Type Filter Bar */}
          {deviceTypes.length > 0 && (
            <div className="flex flex-wrap gap-1.5 p-3 pb-2 border-b">
              <span className="text-xs text-muted-foreground mr-1 self-center">
                Device Type:
              </span>
              {deviceTypes.map((type) => (
                <Badge
                  key={type}
                  variant={selectedDeviceTypes.includes(type) ? "default" : "outline"}
                  className="cursor-pointer text-xs"
                  onClick={() => handleDeviceTypeToggle(type)}
                >
                  {type}
                </Badge>
              ))}
              {selectedDeviceTypes.length > 0 && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-5 px-1 text-xs"
                  onClick={() => onDeviceTypesChange?.([])}
                >
                  Clear
                </Button>
              )}
            </div>
          )}

          <Tabs defaultValue="devices" className="w-full">
            <TabsList className="w-full">
              <TabsTrigger value="devices" className="flex-1">
                <Server className="mr-2 h-4 w-4" />
                Devices
                {devicesTotalCount > 0 && (
                  <Badge variant="secondary" className="ml-2">
                    {devicesTotalCount}
                  </Badge>
                )}
              </TabsTrigger>
              <TabsTrigger value="groups" className="flex-1">
                <Users className="mr-2 h-4 w-4" />
                Groups
                {groupsTotalCount > 0 && (
                  <Badge variant="secondary" className="ml-2">
                    {groupsTotalCount}
                  </Badge>
                )}
              </TabsTrigger>
            </TabsList>

            <TabsContent value="devices" className="p-0">
              <div className="p-2 border-b">
                <div className="relative">
                  <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input
                    placeholder="Search devices by hostname or IP..."
                    value={deviceSearch}
                    onChange={(e) => setDeviceSearch(e.target.value)}
                    className="pl-9"
                  />
                </div>
              </div>
              <div
                ref={devicesScrollRef}
                className="h-[300px] overflow-y-auto"
                onScroll={handleDevicesScroll}
              >
                {devicesLoading ? (
                  <div className="flex items-center justify-center py-8">
                    <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                  </div>
                ) : devicesForList.length === 0 ? (
                  <div className="py-8 text-center text-sm text-muted-foreground">
                    {deviceSearch ? "No devices found matching your search." : "No devices available."}
                  </div>
                ) : (
                  <div className="p-2 space-y-1">
                    {devicesForList.map((device) => (
                      <div
                        key={device.id}
                        className="flex items-center gap-2 rounded-sm px-2 py-1.5 hover:bg-accent cursor-pointer"
                        onClick={() => handleDeviceToggle(device.id)}
                      >
                        <Checkbox
                          checked={selectedDeviceIds.includes(device.id)}
                          className="pointer-events-none"
                        />
                        <div className="flex-1 min-w-0">
                          <div className="font-medium text-sm truncate">{device.hostname}</div>
                          <div className="text-xs text-muted-foreground truncate">
                            {device.ip_address} {device.device_type && `• ${device.device_type}`}
                          </div>
                        </div>
                      </div>
                    ))}
                    {isFetchingNextDevices && (
                      <div className="flex items-center justify-center py-4">
                        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
                      </div>
                    )}
                  </div>
                )}
              </div>
              {devicesForList.length > 0 && devicesForList.length < devicesTotalCount && !isFetchingNextDevices && (
                <div className="p-2 border-t text-xs text-muted-foreground text-center">
                  Showing {devicesForList.length} of {devicesTotalCount} devices. Scroll down to load more.
                </div>
              )}
            </TabsContent>

            <TabsContent value="groups" className="p-0">
              <div className="p-2 border-b">
                <div className="relative">
                  <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input
                    placeholder="Search groups by name..."
                    value={groupSearch}
                    onChange={(e) => setGroupSearch(e.target.value)}
                    className="pl-9"
                  />
                </div>
              </div>

              {/* Groups summary when filter active */}
              {normalizedDeviceTypes.length > 0 && groupsData?.pages?.[0] && (
                <p className="text-xs text-muted-foreground px-3 pt-2">
                  Showing {groupsData.pages[0].total} of {groupsUnfilteredTotal} groups with{" "}
                  {normalizedDeviceTypes.join(", ")} devices
                </p>
              )}

              <div
                ref={groupsScrollRef}
                className="h-[300px] overflow-y-auto"
                onScroll={handleGroupsScroll}
              >
                {groupsLoading ? (
                  <div className="flex items-center justify-center py-8">
                    <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
                  </div>
                ) : groupsForList.length === 0 ? (
                  <div className="py-8 text-center text-sm text-muted-foreground">
                    {groupSearch ? "No groups found matching your search." : "No groups available."}
                  </div>
                ) : (
                  <div className="p-2 space-y-1">
                    {groupsForList.map((group) => {
                      const filteredCount = "filtered_device_count" in group ? (group as any).filtered_device_count : null;
                      const displayCount = filteredCount ?? group.device_count;
                      const countLabel = normalizedDeviceTypes.length > 0
                        ? `${displayCount} ${normalizedDeviceTypes.join("/")} devices`
                        : `${displayCount} devices`;
                      return (
                        <div
                          key={group.id}
                          className="flex items-center gap-2 rounded-sm px-2 py-1.5 hover:bg-accent cursor-pointer"
                          onClick={() => handleGroupToggle(group.id)}
                        >
                          <Checkbox
                            checked={selectedGroupIds.includes(group.id)}
                            className="pointer-events-none"
                          />
                          <div className="flex-1 min-w-0">
                            <div className="font-medium text-sm truncate">
                              {group.name}
                              {displayCount !== undefined && (
                                <span className="ml-2 text-xs text-muted-foreground">
                                  ({countLabel})
                                </span>
                              )}
                            </div>
                            {group.description && (
                              <div className="text-xs text-muted-foreground truncate">
                                {group.description}
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })}
                    {isFetchingNextGroups && (
                      <div className="flex items-center justify-center py-4">
                        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
                      </div>
                    )}
                  </div>
                )}
              </div>
              {groupsForList.length > 0 && groupsForList.length < groupsTotalCount && !isFetchingNextGroups && (
                <div className="p-2 border-t text-xs text-muted-foreground text-center">
                  Showing {groupsForList.length} of {groupsTotalCount} groups. Scroll down to load more.
                </div>
              )}
            </TabsContent>
          </Tabs>
        </PopoverContent>
      </Popover>

      {/* Selected targets display */}
      {(selectedDevices.length > 0 || selectedGroups.length > 0) && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium">Selected Targets:</span>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleClearAll}
              className="h-auto p-1 text-xs"
            >
              Clear All
            </Button>
          </div>

          <div className="flex flex-wrap gap-2">
            {selectedDevices.map((device) => (
              <Badge key={device.id} variant="secondary" className="gap-1">
                <Server className="h-3 w-3" />
                {device.hostname}
                <button
                  onClick={() => handleRemoveDevice(device.id)}
                  className="ml-1 hover:text-destructive"
                >
                  <X className="h-3 w-3" />
                </button>
              </Badge>
            ))}

            {selectedGroups.map((group) => (
              <Badge key={group.id} variant="secondary" className="gap-1">
                <Users className="h-3 w-3" />
                {group.name}
                {group.device_count > 0 && (
                  <span className="text-xs opacity-70">({group.device_count})</span>
                )}
                <button
                  onClick={() => handleRemoveGroup(group.id)}
                  className="ml-1 hover:text-destructive"
                >
                  <X className="h-3 w-3" />
                </button>
              </Badge>
            ))}
          </div>

          <p className="text-sm text-muted-foreground">
            {totalDeviceCount} selected
            {normalizedDeviceTypes.length > 0 && (
              <span className="font-medium"> — filtered to {normalizedDeviceTypes.join(", ")} devices (see Resolved Preview for actual count)</span>
            )}
            {selectedGroups.length > 0 && !normalizedDeviceTypes.length && ` — ${directDeviceCount} direct + ${groupDeviceCount} from ${selectedGroups.length} group${selectedGroups.length > 1 ? "s" : ""}`}
          </p>

          {/* Resolved Devices Preview */}
          <ResolvedDevicesPreview
            deviceIds={selectedDeviceIds}
            groupIds={selectedGroupIds}
            deviceTypes={selectedDeviceTypes}
          />
        </div>
      )}
    </div>
  );
}
