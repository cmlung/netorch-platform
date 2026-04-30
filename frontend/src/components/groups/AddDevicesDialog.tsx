"use client";

import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Search, Check } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { toast } from "sonner";
import { groupsApi } from "@/lib/api/groups";
import { devicesApi } from "@/lib/api/devices";

interface AddDevicesDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  groupId: string;
  onSuccess?: () => void;
}

export function AddDevicesDialog({
  open,
  onOpenChange,
  groupId,
  onSuccess,
}: AddDevicesDialogProps) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [selectedDeviceIds, setSelectedDeviceIds] = useState<Set<string>>(
    new Set()
  );
  const [page, setPage] = useState(1);
  const pageSize = 10;

  // Debounce search
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 300);

    return () => clearTimeout(timer);
  }, [search]);

  // Fetch all devices
  const { data: devicesData, isLoading: isLoadingDevices } = useQuery({
    queryKey: ["devices", debouncedSearch, page, pageSize],
    queryFn: () =>
      devicesApi.list({
        search: debouncedSearch,
        page,
        page_size: pageSize,
      }),
    enabled: open,
  });

  // Fetch devices already in group
  const { data: groupDevicesData, isLoading: isLoadingGroupDevices } = useQuery(
    {
      queryKey: ["group-devices", groupId],
      queryFn: () => groupsApi.getDevices(groupId, 1, 1000), // Get all devices in group
      enabled: open,
    }
  );

  // Filter out devices already in group
  const availableDevices = (devicesData?.data || []).filter(
    (device) => !groupDevicesData?.data.some((gd) => gd.id === device.id)
  );

  // Add devices mutation
  const addDevicesMutation = useMutation({
    mutationFn: (deviceIds: string[]) =>
      groupsApi.addDevices(groupId, { device_ids: deviceIds }),
    onSuccess: (result) => {
      if (result.errors.length > 0) {
        toast.warning(
          `Partially successful: ${result.added_count} devices added, ${result.errors.length} failed`
        );
      } else {
        toast.success(`Successfully added ${result.added_count} devices`);
      }
      queryClient.invalidateQueries({ queryKey: ["group-devices", groupId] });
      setSelectedDeviceIds(new Set());
      onSuccess?.();
    },
    onError: (error: Error) => {
      toast.error(`Failed to add: ${error.message}`);
    },
  });

  const handleToggleDevice = (deviceId: string) => {
    const newSelected = new Set(selectedDeviceIds);
    if (newSelected.has(deviceId)) {
      newSelected.delete(deviceId);
    } else {
      newSelected.add(deviceId);
    }
    setSelectedDeviceIds(newSelected);
  };

  const handleToggleAll = () => {
    if (selectedDeviceIds.size === availableDevices.length) {
      setSelectedDeviceIds(new Set());
    } else {
      setSelectedDeviceIds(new Set(availableDevices.map((d) => d.id)));
    }
  };

  const handleSubmit = () => {
    if (selectedDeviceIds.size === 0) {
      toast.error("Please select at least one device");
      return;
    }

    addDevicesMutation.mutate(Array.from(selectedDeviceIds));
  };

  // Reset state when dialog closes
  useEffect(() => {
    if (!open) {
      setSearch("");
      setDebouncedSearch("");
      setSelectedDeviceIds(new Set());
      setPage(1);
    }
  }, [open]);

  const isLoading = isLoadingDevices || isLoadingGroupDevices;
  const totalPages = devicesData?.pagination?.total_pages || 0;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[600px]">
        <DialogHeader>
          <DialogTitle>Add Devices to Group</DialogTitle>
          <DialogDescription>
            Select devices to add to this group
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {/* Search */}
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search hostname or IP address..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9"
            />
          </div>

          {/* Selected count */}
          {selectedDeviceIds.size > 0 && (
            <div className="flex items-center justify-between p-2 bg-muted rounded-lg">
              <span className="text-sm">
                {selectedDeviceIds.size} devices selected
              </span>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setSelectedDeviceIds(new Set())}
              >
                Clear Selection
              </Button>
            </div>
          )}

          {/* Device list */}
          <ScrollArea className="h-[400px] border rounded-lg">
            {isLoading ? (
              <div className="flex items-center justify-center h-full">
                <div className="text-muted-foreground">Loading...</div>
              </div>
            ) : availableDevices.length === 0 ? (
              <div className="flex items-center justify-center h-full">
                <div className="text-center">
                  <p className="text-muted-foreground">
                    No devices available to add
                  </p>
                  <p className="text-sm text-muted-foreground mt-1">
                    All devices are already in this group
                  </p>
                </div>
              </div>
            ) : (
              <div className="p-4 space-y-2">
                {/* Select all */}
                <div className="flex items-center space-x-2 p-2 border-b">
                  <Checkbox
                    id="select-all"
                    checked={
                      availableDevices.length > 0 &&
                      selectedDeviceIds.size === availableDevices.length
                    }
                    onCheckedChange={handleToggleAll}
                  />
                  <label
                    htmlFor="select-all"
                    className="text-sm font-medium cursor-pointer"
                  >
                    Select All ({availableDevices.length})
                  </label>
                </div>

                {/* Device items */}
                {availableDevices.map((device) => (
                  <div
                    key={device.id}
                    className="flex items-center space-x-2 p-3 rounded-lg hover:bg-muted cursor-pointer"
                    onClick={() => handleToggleDevice(device.id)}
                  >
                    <Checkbox
                      id={device.id}
                      checked={selectedDeviceIds.has(device.id)}
                      onCheckedChange={() => handleToggleDevice(device.id)}
                    />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{device.hostname}</span>
                        <Badge
                          variant={device.is_active ? "default" : "secondary"}
                          className="text-xs"
                        >
                          {device.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </div>
                      <div className="flex items-center gap-4 text-sm text-muted-foreground mt-1">
                        <span className="font-mono">{device.ip_address}</span>
                        <span>{device.device_type}</span>
                        <span>{device.vendor}</span>
                      </div>
                    </div>
                    {selectedDeviceIds.has(device.id) && (
                      <Check className="h-4 w-4 text-primary" />
                    )}
                  </div>
                ))}
              </div>
            )}
          </ScrollArea>

          {/* Pagination — 此 dialog 做 client-side 過濾，
              PaginationFooter 的 total 與實際顯示不一致，
              因此保留簡單的 Previous/Next 導覽 */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between">
              <div className="text-sm text-muted-foreground">
                Page {page} of {totalPages}
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage(Math.max(1, page - 1))}
                  disabled={page === 1}
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage(Math.min(totalPages, page + 1))}
                  disabled={page === totalPages}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={addDevicesMutation.isPending}
          >
            Cancel
          </Button>
          <Button
            type="button"
            onClick={handleSubmit}
            disabled={
              selectedDeviceIds.size === 0 || addDevicesMutation.isPending
            }
          >
            {addDevicesMutation.isPending
              ? "Adding..."
              : `Add ${selectedDeviceIds.size} Devices`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
