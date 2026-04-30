"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { Trash2, Eye } from "lucide-react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { DeleteConfirmationDialog } from "@/components/common/DeleteConfirmationDialog";
import { PaginationFooter } from "@/components/ui/pagination-footer";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";
import { toast } from "sonner";
import { groupsApi } from "@/lib/api/groups";
import { usePermissions } from "@/hooks/usePermissions";
import type { Device } from "@/types/device";

const STORAGE_KEY = "netorch-group-devices-page-size";

interface GroupDeviceListProps {
  groupId: string;
}

export function GroupDeviceList({ groupId }: GroupDeviceListProps) {
  const { can } = usePermissions();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(() => getStoredPageSize(STORAGE_KEY));
  const [removingDevice, setRemovingDevice] = useState<Device | null>(null);

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setPageSize(newSize);
    setPage(1);
  };

  // Fetch devices in group
  const {
    data: devicesData,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["group-devices", groupId, page, pageSize],
    queryFn: () => groupsApi.getDevices(groupId, page, pageSize),
  });

  // Remove device mutation
  const removeMutation = useMutation({
    mutationFn: (deviceId: string) => groupsApi.removeDevice(groupId, deviceId),
    onSuccess: () => {
      toast.success("Device removed from group");
      queryClient.invalidateQueries({ queryKey: ["group-devices", groupId] });
      setRemovingDevice(null);
    },
    onError: (error: Error) => {
      toast.error(`Failed to remove: ${error.message}`);
    },
  });

  usePageOverflowCorrection(page, devicesData?.pagination?.total_pages, setPage);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-32">
        <div className="text-muted-foreground">Loading...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center h-32">
        <div className="text-destructive">Failed to load: {error.message}</div>
      </div>
    );
  }

  const devices = devicesData?.data || [];
  const total = devicesData?.pagination?.total || 0;
  const totalPages = devicesData?.pagination?.total_pages || 0;

  if (devices.length === 0) {
    return (
      <div className="flex items-center justify-center h-32 border rounded-lg">
        <div className="text-center">
          <p className="text-muted-foreground">No devices in this group yet</p>
          <p className="text-sm text-muted-foreground mt-1">
            Click the &quot;Add Devices&quot; button above to get started
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Table */}
      <div className="border rounded-lg">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Hostname</TableHead>
              <TableHead>IP Address</TableHead>
              <TableHead>Vendor</TableHead>
              <TableHead>Site</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="w-[120px]">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {devices.map((device) => (
              <TableRow key={device.id}>
                <TableCell className="font-medium">{device.hostname}</TableCell>
                <TableCell className="font-mono text-sm">
                  {device.ip_address}
                </TableCell>
                <TableCell>{device.vendor || "-"}</TableCell>
                <TableCell>
                  {device.site_id || (
                    <span className="text-muted-foreground">-</span>
                  )}
                </TableCell>
                <TableCell>
                  <Badge variant={device.is_active ? "default" : "secondary"}>
                    {device.is_active ? "Active" : "Inactive"}
                  </Badge>
                </TableCell>
                <TableCell>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => router.push(`/devices/${device.id}`)}
                    >
                      <Eye className="h-4 w-4" />
                    </Button>
                    {can("group", "update") && (
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => setRemovingDevice(device)}
                      >
                        <Trash2 className="h-4 w-4 text-destructive" />
                      </Button>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      {/* Pagination */}
      {devicesData && (
        <PaginationFooter
          page={page}
          pageSize={pageSize}
          total={total}
          totalPages={totalPages}
          onPageChange={setPage}
          onPageSizeChange={handlePageSizeChange}
          noun="devices"
        />
      )}

      {/* Remove Device Dialog */}
      <DeleteConfirmationDialog
        open={!!removingDevice}
        onOpenChange={(open) => !open && setRemovingDevice(null)}
        onConfirm={() => {
          if (removingDevice) {
            removeMutation.mutate(removingDevice.id);
          }
        }}
        title="Confirm Remove Device"
        description={
          <>
            Are you sure you want to remove Device{" "}
            <strong>&quot;{removingDevice?.hostname}&quot;</strong> from this
            group?
            <br />
            <br />
            The device itself will not be deleted, only removed from this group.
          </>
        }
        isDeleting={removeMutation.isPending}
        deleteLabel="Confirm Remove"
      />
    </div>
  );
}
