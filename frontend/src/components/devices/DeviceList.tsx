"use client";

import { useState, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { devicesApi } from "@/lib/api/devices";
import { MultiSelect } from "@/components/ui/multi-select";
import { useSolarWindsSync } from "@/hooks/useSolarWindsSync";
import type { Device, DeviceFilters } from "@/types/device";
import { BatchCredentialAssociation } from "./BatchCredentialAssociation";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { SortableTableHead, SortOrder } from "@/components/ui/sortable-table-head";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { toast } from "sonner";
import {
  MoreHorizontal,
  Search,
  Plus,
  Edit,
  Trash2,
  Eye,
  Upload,
  Download,
  Server,
  Wifi,
  WifiOff,
  Key,
  Loader2,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { DeleteConfirmationDialog } from "@/components/common/DeleteConfirmationDialog";
import { PaginationFooter } from "@/components/ui/pagination-footer";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";
import { usePermissions } from "@/hooks/usePermissions";

const STORAGE_KEY = "netorch-devices-page-size";

interface DeviceListProps {
  onCreateDevice: () => void;
  onEditDevice: (device: Device) => void;
  onViewDevice: (device: Device) => void;
  onImportDevices: () => void;
}

export function DeviceList({
  onCreateDevice,
  onEditDevice,
  onViewDevice,
  onImportDevices,
}: DeviceListProps) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<DeviceFilters>(() => ({
    page: 1,
    page_size: getStoredPageSize(STORAGE_KEY),
    sort_by: "hostname",
    sort_order: "asc",
  }));
  const [selectedDevices, setSelectedDevices] = useState<Set<string>>(
    new Set()
  );
  const [isDeleting, setIsDeleting] = useState(false);
  const [deviceToDelete, setDeviceToDelete] = useState<Device | null>(null);
  const [isBatchDeleteDialogOpen, setIsBatchDeleteDialogOpen] = useState(false);
  const [batchCredentialDialogOpen, setBatchCredentialDialogOpen] =
    useState(false);
  const [selectedRegions, setSelectedRegions] = useState<string[]>([]);

  // Fetch devices
  const { data, isLoading, error } = useQuery({
    queryKey: ["devices", filters],
    queryFn: () => devicesApi.list(filters),
    refetchInterval: 5000, // Auto-refresh every 5 seconds
    refetchOnWindowFocus: true,
    staleTime: 0, // Ensure data is fetched immediately on mount
    refetchOnMount: true,
  });

  // Fetch available vendors (dynamic from DB)
  const { data: vendorsData, isLoading: isVendorsLoading } = useQuery({
    queryKey: ["devices", "vendors"],
    queryFn: () => devicesApi.getVendors(),
    staleTime: 60000,
    refetchOnWindowFocus: false,
  });

  // Fetch available regions
  const { data: regionsData, isLoading: isRegionsLoading } = useQuery({
    queryKey: ["devices", "regions"],
    queryFn: () => devicesApi.getRegions(),
    staleTime: 60000,
    refetchOnWindowFocus: false,
  });

  // Delete device mutation
  const deleteMutation = useMutation({
    mutationFn: devicesApi.delete,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["devices"] });
      toast.success("Device deleted");
      setDeviceToDelete(null);
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to delete device");
    },
  });

  // SolarWinds sync with status polling
  const { startSync, isPending: isSyncing } = useSolarWindsSync({
    onSuccess: () => {
      // Refresh device list after successful sync
      queryClient.invalidateQueries({ queryKey: ["devices"] });
    },
  });

  const handleSync = () => {
    // 預設同步全部來源（不傳 sourceId 即為全部）
    startSync(undefined);
  };

  const handleSearch = (value: string) => {
    setFilters((prev) => ({ ...prev, search: value, page: 1 }));
    setSelectedDevices(new Set());
  };

  const handleVendorFilter = (value: string) => {
    setFilters((prev) => ({
      ...prev,
      vendor: value === "all" ? undefined : value,
      page: 1,
    }));
    setSelectedDevices(new Set());
  };

  const handleStatusFilter = (value: string) => {
    setFilters((prev) => ({
      ...prev,
      is_active: value === "all" ? undefined : value === "active",
      page: 1,
    }));
    setSelectedDevices(new Set());
  };

  const handleRegionFilter = (values: string[]) => {
    setSelectedRegions(values);
    setFilters((prev) => ({
      ...prev,
      regions: values.length > 0 ? values : undefined,
      page: 1,
    }));
    setSelectedDevices(new Set());
  };

  const handleSort = (field: string) => {
    setFilters((prev) => ({
      ...prev,
      sort_by: field,
      sort_order:
        prev.sort_by === field && prev.sort_order === "asc" ? "desc" : "asc",
      page: 1,
    }));
  };

  const handleDelete = (device: Device) => {
    setDeviceToDelete(device);
  };

  const confirmDelete = () => {
    if (deviceToDelete) {
      deleteMutation.mutate(deviceToDelete.id);
    }
  };

  const handlePageChange = (newPage: number) => {
    setFilters((prev) => ({ ...prev, page: newPage }));
    setSelectedDevices(new Set());
  };

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setFilters((prev) => ({ ...prev, page_size: newSize, page: 1 }));
    setSelectedDevices(new Set());
  };

  usePageOverflowCorrection(filters.page, data?.pagination?.total_pages, handlePageChange);

  const handleSelectAll = (checked: boolean) => {
    if (checked && data?.data) {
      setSelectedDevices(new Set(data.data.map((device) => device.id)));
    } else {
      setSelectedDevices(new Set());
    }
  };

  const handleSelectDevice = (deviceId: string, checked: boolean) => {
    const newSelected = new Set(selectedDevices);
    if (checked) {
      newSelected.add(deviceId);
    } else {
      newSelected.delete(deviceId);
    }
    setSelectedDevices(newSelected);
  };

  const handleBatchDelete = async () => {
    if (selectedDevices.size === 0) {
      toast.error("Please select devices to delete");
      return;
    }
    setIsBatchDeleteDialogOpen(true);
  };

  const confirmBatchDelete = async () => {

    setIsDeleting(true);
    let successCount = 0;
    let failCount = 0;

    for (const deviceId of selectedDevices) {
      try {
        await devicesApi.delete(deviceId);
        successCount++;
      } catch (error) {
        failCount++;
        console.error(`Failed to delete device ${deviceId}:`, error);
      }
    }

    setIsDeleting(false);
    setSelectedDevices(new Set());
    setIsBatchDeleteDialogOpen(false);
    queryClient.invalidateQueries({ queryKey: ["devices"] });

    if (failCount === 0) {
      toast.success(`Successfully deleted ${successCount} devices`);
    } else {
      toast.warning(
        `Deletion completed: ${successCount} succeeded, ${failCount} failed`
      );
    }
  };

  // 將 regions 轉換為 MultiSelect 需要的格式
  const regionOptions = useMemo(
    () => (regionsData ?? []).map((region) => ({ value: region, label: region })),
    [regionsData],
  );

  if (error) {
    return (
      <div className="rounded-lg border border-destructive bg-destructive/10 p-4">
        <p className="text-sm text-destructive">Failed to load device list</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="relative w-64">
            <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search devices..."
              className="pl-8"
              value={filters.search || ""}
              onChange={(e) => handleSearch(e.target.value)}
            />
          </div>

          {/* Vendor Filter */}
          <Select
            value={filters.vendor || "all"}
            onValueChange={handleVendorFilter}
            disabled={isVendorsLoading}
          >
            <SelectTrigger className="w-[150px]">
              <SelectValue placeholder="Vendor" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Vendors</SelectItem>
              {(vendorsData ?? []).map((vendor) => (
                <SelectItem key={vendor} value={vendor}>
                  {vendor}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          {/* Status Filter */}
          <Select
            value={
              filters.is_active === undefined
                ? "all"
                : filters.is_active
                  ? "active"
                  : "inactive"
            }
            onValueChange={handleStatusFilter}
          >
            <SelectTrigger className="w-[120px]">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Status</SelectItem>
              <SelectItem value="active">Active</SelectItem>
              <SelectItem value="inactive">Inactive</SelectItem>
            </SelectContent>
          </Select>

          {/* Region Filter - Multi-select */}
          <MultiSelect
            options={regionOptions}
            selected={selectedRegions}
            onChange={handleRegionFilter}
            placeholder="All Regions"
            emptyMessage="No regions found."
            className="w-[120px] h-9"
            disabled={isRegionsLoading || !regionsData?.length}
          />

          {selectedDevices.size > 0 && (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setBatchCredentialDialogOpen(true)}
              >
                <Key className="mr-2 h-4 w-4" />
                Batch Associate Credential ({selectedDevices.size})
              </Button>
              {can("device", "delete") && (
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={handleBatchDelete}
                  disabled={isDeleting}
                >
                  <Trash2 className="mr-2 h-4 w-4" />
                  Delete Selected ({selectedDevices.size})
                </Button>
              )}
            </>
          )}
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            onClick={handleSync}
            disabled={isSyncing}
          >
            {isSyncing ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Download className="mr-2 h-4 w-4" />
            )}
            {isSyncing ? "Syncing..." : "Sync SolarWinds"}
          </Button>
          {can("device", "create") && (
            <Button variant="outline" onClick={onImportDevices}>
              <Upload className="mr-2 h-4 w-4" />
              Import
            </Button>
          )}
          {can("device", "create") && (
            <Button onClick={onCreateDevice}>
              <Plus className="mr-2 h-4 w-4" />
              Add Device
            </Button>
          )}
        </div>
      </div>

      {/* Table */}
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              {can("device", "delete") && (
                <TableHead className="w-12">
                  <Checkbox
                    checked={Boolean(
                      data?.data &&
                      data.data.length > 0 &&
                      selectedDevices.size === data.data.length
                    )}
                    onCheckedChange={handleSelectAll}
                    aria-label="Select all"
                  />
                </TableHead>
              )}
              <SortableTableHead
                field="site_id"
                currentSortBy={filters.sort_by || "hostname"}
                currentSortOrder={(filters.sort_order || "asc") as SortOrder}
                onSort={handleSort}
              >
                Site ID
              </SortableTableHead>
              <SortableTableHead
                field="region"
                currentSortBy={filters.sort_by || "hostname"}
                currentSortOrder={(filters.sort_order || "asc") as SortOrder}
                onSort={handleSort}
              >
                Region
              </SortableTableHead>
              <SortableTableHead
                field="hostname"
                currentSortBy={filters.sort_by || "hostname"}
                currentSortOrder={(filters.sort_order || "asc") as SortOrder}
                onSort={handleSort}
              >
                Hostname
              </SortableTableHead>
              <SortableTableHead
                field="ip_address"
                currentSortBy={filters.sort_by || "hostname"}
                currentSortOrder={(filters.sort_order || "asc") as SortOrder}
                onSort={handleSort}
              >
                IP Address
              </SortableTableHead>
              <SortableTableHead
                field="vendor"
                currentSortBy={filters.sort_by || "hostname"}
                currentSortOrder={(filters.sort_order || "asc") as SortOrder}
                onSort={handleSort}
              >
                Vendor
              </SortableTableHead>
              <SortableTableHead
                field="is_active"
                currentSortBy={filters.sort_by || "hostname"}
                currentSortOrder={(filters.sort_order || "asc") as SortOrder}
                onSort={handleSort}
              >
                Status
              </SortableTableHead>
              <SortableTableHead
                field="updated_at"
                currentSortBy={filters.sort_by || "hostname"}
                currentSortOrder={(filters.sort_order || "asc") as SortOrder}
                onSort={handleSort}
              >
                Updated
              </SortableTableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={9} className="text-center">
                  Loading...
                </TableCell>
              </TableRow>
            ) : !data?.data || data.data.length === 0 ? (
              <TableRow>
                <TableCell colSpan={9} className="text-center">
                  No devices found
                </TableCell>
              </TableRow>
            ) : (
              data.data.map((device) => (
                <TableRow
                  key={device.id}
                  className="cursor-pointer hover:bg-muted/50"
                  onClick={() => onViewDevice(device)}
                >
                  {can("device", "delete") && (
                    <TableCell onClick={(e) => e.stopPropagation()}>
                      <Checkbox
                        checked={selectedDevices.has(device.id)}
                        onCheckedChange={(checked) =>
                          handleSelectDevice(device.id, checked as boolean)
                        }
                        aria-label={`Select ${device.hostname}`}
                      />
                    </TableCell>
                  )}
                  <TableCell>
                    {device.site_id ? (
                      <span className="font-mono">{device.site_id}</span>
                    ) : (
                      <span className="text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell>
                    {device.region ? (
                      <Badge variant="secondary">
                        {device.region}
                      </Badge>
                    ) : (
                      <span className="text-sm text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell className="font-medium">
                    <div className="flex items-center gap-2">
                      <Server className="h-4 w-4 text-muted-foreground" />
                      {device.hostname}
                    </div>
                  </TableCell>
                  <TableCell>
                    <code className="text-sm">{device.ip_address}</code>
                  </TableCell>
                  <TableCell>
                    {device.vendor || "-"}
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant={device.is_active ? "default" : "secondary"}
                      className={
                        device.is_active
                          ? "bg-green-500 hover:bg-green-600"
                          : "bg-gray-500 hover:bg-gray-600"
                      }
                    >
                      <div className="flex items-center gap-1">
                        {device.is_active ? (
                          <Wifi className="h-3 w-3" />
                        ) : (
                          <WifiOff className="h-3 w-3" />
                        )}
                        {device.is_active ? "Active" : "Inactive"}
                      </div>
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <span className="text-sm text-muted-foreground">
                      {formatDistanceToNow(new Date(device.updated_at), {
                        addSuffix: true,
                      })}
                    </span>
                  </TableCell>
                  <TableCell className="text-right">
                    <DropdownMenu>
                      <DropdownMenuTrigger
                        asChild
                        onClick={(e) => e.stopPropagation()}
                      >
                        <Button variant="ghost" className="h-8 w-8 p-0">
                          <span className="sr-only">Open menu</span>
                          <MoreHorizontal className="h-4 w-4" />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuLabel>Actions</DropdownMenuLabel>
                        <DropdownMenuItem
                          onClick={(e) => {
                            e.stopPropagation();
                            onViewDevice(device);
                          }}
                        >
                          <Eye className="mr-2 h-4 w-4" />
                          View Details
                        </DropdownMenuItem>
                        {can("device", "update") && (
                          <DropdownMenuItem
                            onClick={(e) => {
                              e.stopPropagation();
                              onEditDevice(device);
                            }}
                          >
                            <Edit className="mr-2 h-4 w-4" />
                            Edit
                          </DropdownMenuItem>
                        )}
                        {can("device", "delete") && (
                          <>
                            <DropdownMenuSeparator />
                            <DropdownMenuItem
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDelete(device);
                              }}
                              className="text-destructive"
                            >
                              <Trash2 className="mr-2 h-4 w-4" />
                              Delete
                            </DropdownMenuItem>
                          </>
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Pagination Footer */}
      {data?.pagination && (
        <PaginationFooter
          page={data.pagination.page}
          pageSize={data.pagination.page_size}
          total={data.pagination.total}
          totalPages={data.pagination.total_pages}
          onPageChange={handlePageChange}
          onPageSizeChange={handlePageSizeChange}
          noun="devices"
        />
      )}

      {/* Batch Credential Association Dialog */}
      <BatchCredentialAssociation
        selectedDeviceIds={selectedDevices}
        open={batchCredentialDialogOpen}
        onClose={() => {
          setBatchCredentialDialogOpen(false);
          setSelectedDevices(new Set()); // Clear selection after batch operation
        }}
      />
      {/* Delete Confirmation Dialog */}
      <DeleteConfirmationDialog
        open={!!deviceToDelete}
        onOpenChange={(open) => !open && setDeviceToDelete(null)}
        onConfirm={confirmDelete}
        title="Confirm Delete Device"
        description={
          <>
            Are you sure you want to delete device <strong>&quot;{deviceToDelete?.hostname}&quot;</strong>?
            <br />
            <br />
            This action cannot be undone.
          </>
        }
        isDeleting={deleteMutation.isPending}
      />

      {/* Batch Delete Confirmation Dialog */}
      <DeleteConfirmationDialog
        open={isBatchDeleteDialogOpen}
        onOpenChange={setIsBatchDeleteDialogOpen}
        onConfirm={confirmBatchDelete}
        title="Confirm Delete Selected Devices"
        description={
          <>
            Are you sure you want to delete <strong>{selectedDevices.size}</strong>{" "}
            selected devices?
            <br />
            <br />
            This action cannot be undone.
          </>
        }
        isDeleting={isDeleting}
      />
    </div>
  );
}
