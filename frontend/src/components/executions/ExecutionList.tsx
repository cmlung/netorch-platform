"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { executionsApi } from "@/lib/api/executions";
import type { Execution, ExecutionFilters } from "@/types/execution";
import { EXECUTION_STATUS_COLORS, getDisplayStatus } from "@/types/execution";
import Link from "next/link";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "sonner";
import {
  Search,
  RotateCw,
  XCircle,
  Clock,
  CheckCircle,
  AlertCircle,
  Loader2,
  MinusCircle,
  Trash2,
} from "lucide-react";
import { formatDistanceToNow, format } from "date-fns";
import { useRouter } from "next/navigation";
import { DeleteConfirmationDialog } from "@/components/common/DeleteConfirmationDialog";
import { PaginationFooter } from "@/components/ui/pagination-footer";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";
import { usePermissions } from "@/hooks/usePermissions";

const STORAGE_KEY = "netorch-executions-page-size";

interface ExecutionListProps {
  taskId?: string;
  deviceId?: string;
}

export function ExecutionList({ taskId, deviceId }: ExecutionListProps) {
  const { can } = usePermissions();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<ExecutionFilters>(() => ({
    task_id: taskId,
    device_id: deviceId,
    page: 1,
    page_size: getStoredPageSize(STORAGE_KEY),
  }));
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [executionToDelete, setExecutionToDelete] = useState<Execution | null>(
    null
  );
  const [isBatchDeleteDialogOpen, setIsBatchDeleteDialogOpen] = useState(false);

  // Fetch executions
  const { data, isLoading, error } = useQuery({
    queryKey: ["executions", filters],
    queryFn: () => executionsApi.list(filters),
    refetchInterval: 5000, // Auto-refresh every 5 seconds
    refetchOnWindowFocus: true, // Refetch when window regains focus
    staleTime: 0, // Always consider data stale to force refetch on mount
    refetchOnMount: true,
  });

  // Delete execution mutation
  const deleteMutation = useMutation({
    mutationFn: executionsApi.delete,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      toast.success("Execution deleted successfully");
      setExecutionToDelete(null);
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to delete execution");
    },
  });

  // Batch delete mutation
  const batchDeleteMutation = useMutation({
    mutationFn: executionsApi.batchDelete,
    onSuccess: () => {
      setSelectedIds(new Set());
      queryClient.invalidateQueries({ queryKey: ["executions"] });
      toast.success("Executions deleted successfully");
      setIsBatchDeleteDialogOpen(false);
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to delete executions");
    },
  });

  const handleSearch = (value: string) => {
    setFilters((prev) => ({ ...prev, search: value, page: 1 }));
  };

  const handleStatusFilter = (value: string) => {
    setFilters((prev) => ({
      ...prev,
      status: value === "all" ? undefined : (value as any),
      page: 1,
    }));
  };

  const handleDelete = (execution: Execution) => {
    setExecutionToDelete(execution);
  };

  const confirmDelete = () => {
    if (executionToDelete) {
      deleteMutation.mutate(executionToDelete.id);
    }
  };

  const handleBatchDelete = () => {
    if (selectedIds.size === 0) {
      toast.error("Please select at least one execution to delete");
      return;
    }
    setIsBatchDeleteDialogOpen(true);
  };

  const confirmBatchDelete = () => {
    batchDeleteMutation.mutate(Array.from(selectedIds));
  };

  const handleSelectAll = (checked: boolean) => {
    if (checked && data?.data) {
      // Select all executions
      const allIds = data.data.map((exec) => exec.id);
      setSelectedIds(new Set(allIds));
    } else {
      setSelectedIds(new Set());
    }
  };

  const handleSelectOne = (id: string, checked: boolean) => {
    const newSelected = new Set(selectedIds);
    if (checked) {
      newSelected.add(id);
    } else {
      newSelected.delete(id);
    }
    setSelectedIds(newSelected);
  };

  const handleViewDetails = (execution: Execution) => {
    router.push(`/executions/${execution.id}`);
  };

  const handlePageChange = (newPage: number) => {
    setFilters((prev) => ({ ...prev, page: newPage }));
    setSelectedIds(new Set());
  };

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setFilters((prev) => ({ ...prev, page_size: newSize, page: 1 }));
    setSelectedIds(new Set());
  };

  usePageOverflowCorrection(filters.page, data?.pagination?.total_pages, handlePageChange);

  const getStatusIcon = (status: Execution["status"]) => {
    switch (status) {
      case "pending":
        return <Clock className="h-4 w-4" />;
      case "running":
        return <Loader2 className="h-4 w-4 animate-spin" />;
      case "completed":
        return <CheckCircle className="h-4 w-4" />;
      case "failed":
        return <AlertCircle className="h-4 w-4" />;
      case "skipped":
        return <MinusCircle className="h-4 w-4" />;
      case "cancelled":
        return <XCircle className="h-4 w-4" />;
      default:
        return <Clock className="h-4 w-4" />;
    }
  };

  const getStatusLabel = (status: Execution["status"]) => {
    return status.charAt(0).toUpperCase() + status.slice(1);
  };

  const formatDuration = (duration?: number) => {
    if (!duration) return "-";
    if (duration < 60) return `${duration}s`;
    const minutes = Math.floor(duration / 60);
    const seconds = duration % 60;
    return `${minutes}m ${seconds}s`;
  };

  if (error) {
    return (
      <div className="rounded-lg border border-destructive bg-destructive/10 p-4">
        <p className="text-sm text-destructive">
          Failed to load execution list
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      {!taskId && !deviceId && (
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            {/* Search Box */}
            <div className="relative w-64">
              <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search executions..."
                className="pl-8"
                value={filters.search || ""}
                onChange={(e) => handleSearch(e.target.value)}
              />
            </div>

            {/* Status Filter */}
            <Select
              value={filters.status || "all"}
              onValueChange={handleStatusFilter}
            >
              <SelectTrigger className="w-[180px]">
                <SelectValue placeholder="Status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Status</SelectItem>
                <SelectItem value="pending">Pending</SelectItem>
                <SelectItem value="running">Running</SelectItem>
                <SelectItem value="completed">Completed</SelectItem>
                <SelectItem value="failed">Failed</SelectItem>
                <SelectItem value="cancelled">Cancelled</SelectItem>
                <SelectItem value="skipped">Skipped</SelectItem>
              </SelectContent>
            </Select>

            {/* Refresh Button */}
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                queryClient.refetchQueries({ queryKey: ["executions"] })
              }
            >
              <RotateCw className="mr-2 h-4 w-4" />
              Refresh
            </Button>

            {/* Batch Delete Button */}
            {can("execution", "cancel") && selectedIds.size > 0 && (
              <Button
                onClick={handleBatchDelete}
                disabled={batchDeleteMutation.isPending}
                variant="destructive"
                size="sm"
              >
                {batchDeleteMutation.isPending ? (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                ) : (
                  <Trash2 className="mr-2 h-4 w-4" />
                )}
                Delete Selected ({selectedIds.size})
              </Button>
            )}
          </div>
        </div>
      )}

      {/* Table */}
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              {can("execution", "cancel") && (
                <TableHead className="w-[50px]">
                  <Checkbox
                    checked={
                      data?.data &&
                      data.data.length > 0 &&
                      data.data.every((exec) => selectedIds.has(exec.id))
                    }
                    onCheckedChange={handleSelectAll}
                  />
                </TableHead>
              )}
              <TableHead>Status</TableHead>
              <TableHead>Task</TableHead>
              <TableHead>Device</TableHead>
              <TableHead>Run ID</TableHead>
              <TableHead>Start Time</TableHead>
              <TableHead>Duration</TableHead>
              <TableHead>Retry Count</TableHead>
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
                  No executions found
                </TableCell>
              </TableRow>
            ) : (
              data.data.map((execution) => (
                <TableRow
                  key={execution.id}
                  className="cursor-pointer hover:bg-muted/50 group"
                  onClick={() => handleViewDetails(execution)}
                >
                  {can("execution", "cancel") && (
                    <TableCell onClick={(e) => e.stopPropagation()}>
                      <Checkbox
                        checked={selectedIds.has(execution.id)}
                        onCheckedChange={(checked) =>
                          handleSelectOne(execution.id, checked as boolean)
                        }
                      />
                    </TableCell>
                  )}
                  <TableCell>
                    <Badge
                      variant="default"
                      className={
                        EXECUTION_STATUS_COLORS[getDisplayStatus(execution)]
                      }
                    >
                      <span className="flex items-center gap-1">
                        {getStatusIcon(getDisplayStatus(execution))}
                        {getStatusLabel(getDisplayStatus(execution))}
                      </span>
                    </Badge>
                  </TableCell>
                  <TableCell className="font-medium">
                    {execution.task ? (
                      <Link
                        href={`/tasks/${execution.task.id}`}
                        className="text-blue-500 hover:text-blue-600 hover:underline"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {execution.task.name}
                      </Link>
                    ) : (
                      <span className="text-sm text-muted-foreground">
                        {execution.task_id.substring(0, 8)}...
                      </span>
                    )}
                  </TableCell>
                  <TableCell>
                    {execution.device ? (
                      <div className="flex flex-col">
                        <Link
                          href={`/devices/${execution.device.id}`}
                          className="text-sm text-blue-500 hover:text-blue-600 hover:underline"
                          onClick={(e) => e.stopPropagation()}
                        >
                          {execution.device.hostname}
                        </Link>
                        {execution.device.ip_address && (
                          <span className="text-xs text-muted-foreground">
                            {execution.device.ip_address}
                          </span>
                        )}
                      </div>
                    ) : execution.device_id ? (
                      <span className="text-sm text-muted-foreground">
                        {execution.device_id.substring(0, 8)}...
                      </span>
                    ) : (
                      <span className="text-sm text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell onClick={(e) => e.stopPropagation()}>
                    {execution.run_id ? (
                      <Link
                        href={`/executions/runs/${execution.run_id}`}
                        className="font-mono text-xs bg-muted px-1.5 py-0.5 rounded hover:bg-muted-foreground/20"
                      >
                        {execution.run_id.slice(0, 8)}
                      </Link>
                    ) : (
                      <span className="text-xs text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell>
                    {execution.start_time ? (
                      <div className="flex flex-col">
                        <span className="text-sm">
                          {format(
                            new Date(execution.start_time),
                            "MMM dd, HH:mm:ss"
                          )}
                        </span>
                        <span className="text-xs text-muted-foreground">
                          {formatDistanceToNow(new Date(execution.start_time), {
                            addSuffix: true,
                          })}
                        </span>
                      </div>
                    ) : (
                      <span className="text-sm text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell>
                    <span className="text-sm text-muted-foreground">
                      {formatDuration(execution.duration)}
                    </span>
                  </TableCell>
                  <TableCell>
                    {execution.retry_count > 0 ? (
                      <Badge variant="outline">{execution.retry_count}</Badge>
                    ) : (
                      <span className="text-sm text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    {can("execution", "cancel") && (
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 opacity-0 group-hover:opacity-100 transition-opacity"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDelete(execution);
                        }}
                      >
                        <Trash2 className="h-4 w-4 text-muted-foreground hover:text-destructive" />
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Pagination */}
      {data?.pagination && (
        <PaginationFooter
          page={data.pagination.page}
          pageSize={data.pagination.page_size}
          total={data.pagination.total}
          totalPages={data.pagination.total_pages}
          onPageChange={handlePageChange}
          onPageSizeChange={handlePageSizeChange}
          noun="executions"
        />
      )}
      {/* Delete Confirmation Dialog */}
      <DeleteConfirmationDialog
        open={!!executionToDelete}
        onOpenChange={(open) => !open && setExecutionToDelete(null)}
        onConfirm={confirmDelete}
        title="Confirm Delete Execution"
        description={
          <>
            Are you sure you want to delete this execution?
            {executionToDelete?.status === "running" && (
              <>
                <br />
                <br />
                <span className="font-semibold text-yellow-600">
                  ⚠️ This execution is currently running and will be cancelled
                  first.
                </span>
              </>
            )}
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
        title="Confirm Delete Selected Executions"
        description={
          <>
            Are you sure you want to delete <strong>{selectedIds.size}</strong>{" "}
            selected execution(s)?
            {data?.data?.filter(
              (exec) => selectedIds.has(exec.id) && exec.status === "running"
            ).length ? (
              <>
                <br />
                <br />
                <span className="font-semibold text-yellow-600">
                  ⚠️{" "}
                  {
                    data.data.filter(
                      (exec) =>
                        selectedIds.has(exec.id) && exec.status === "running"
                    ).length
                  }{" "}
                  running execution(s) will be cancelled first.
                </span>
              </>
            ) : null}
            <br />
            <br />
            This action cannot be undone.
          </>
        }
        isDeleting={batchDeleteMutation.isPending}
      />
    </div>
  );
}
