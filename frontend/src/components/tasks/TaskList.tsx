"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { tasksApi } from "@/lib/api/tasks";
import type { Task, TaskFilters } from "@/types/task";
import { TASK_TYPES } from "@/types/task";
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
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { toast } from "sonner";
import {
  MoreHorizontal,
  Search,
  Plus,
  Edit,
  Trash2,
  Eye,
  Play,
  FileCode,
  FileText,
  Terminal,
  Calendar,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { DeleteConfirmationDialog } from "@/components/common/DeleteConfirmationDialog";
import { PaginationFooter } from "@/components/ui/pagination-footer";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";
import { usePermissions } from "@/hooks/usePermissions";

const STORAGE_KEY = "netorch-tasks-page-size";

interface TaskListProps {
  onCreateTask: () => void;
  onEditTask: (task: Task) => void;
  onViewTask: (task: Task) => void;
  onExecuteTask: (task: Task) => void;
  onScheduleTask: (task: Task) => void;
}

export function TaskList({
  onCreateTask,
  onEditTask,
  onViewTask,
  onExecuteTask,
  onScheduleTask,
}: TaskListProps) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<TaskFilters>(() => ({
    page: 1,
    page_size: getStoredPageSize(STORAGE_KEY),
  }));
  const [selectedTasks, setSelectedTasks] = useState<Set<string>>(new Set());
  const [isDeleting, setIsDeleting] = useState(false);
  const [taskToDelete, setTaskToDelete] = useState<Task | null>(null);
  const [isBatchDeleteDialogOpen, setIsBatchDeleteDialogOpen] = useState(false);

  // Fetch tasks
  const { data, isLoading, error } = useQuery({
    queryKey: ["tasks", filters],
    queryFn: () => tasksApi.list(filters),
    refetchInterval: 5000, // Auto-refresh every 5 seconds
    refetchOnWindowFocus: true,
    staleTime: 0, // Ensure data is fetched immediately on mount
    refetchOnMount: true,
  });

  // Delete task mutation
  const deleteMutation = useMutation({
    mutationFn: tasksApi.delete,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      toast.success("Task deleted successfully");
      setTaskToDelete(null);
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to delete task");
    },
  });

  const handleSearch = (value: string) => {
    setFilters((prev) => ({ ...prev, search: value, page: 1 }));
  };

  const handleTaskTypeFilter = (value: string) => {
    setFilters((prev) => ({
      ...prev,
      task_type: value === "all" ? undefined : (value as Task["task_type"]),
      page: 1,
    }));
  };

  const handleDelete = (task: Task) => {
    setTaskToDelete(task);
  };

  const confirmDelete = () => {
    if (taskToDelete) {
      deleteMutation.mutate(taskToDelete.id);
    }
  };

  const handlePageChange = (newPage: number) => {
    setFilters((prev) => ({ ...prev, page: newPage }));
    setSelectedTasks(new Set());
  };

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setFilters((prev) => ({ ...prev, page_size: newSize, page: 1 }));
    setSelectedTasks(new Set());
  };

  usePageOverflowCorrection(filters.page, data?.pagination?.total_pages, handlePageChange);

  const handleSelectAll = (checked: boolean) => {
    if (checked && data?.data) {
      setSelectedTasks(new Set(data.data.map((task) => task.id)));
    } else {
      setSelectedTasks(new Set());
    }
  };

  const handleSelectTask = (taskId: string, checked: boolean) => {
    const newSelected = new Set(selectedTasks);
    if (checked) {
      newSelected.add(taskId);
    } else {
      newSelected.delete(taskId);
    }
    setSelectedTasks(newSelected);
  };

  const handleBatchDelete = async () => {
    if (selectedTasks.size === 0) {
      toast.error("Please select tasks to delete");
      return;
    }
    setIsBatchDeleteDialogOpen(true);
  };

  const confirmBatchDelete = async () => {
    setIsDeleting(true);
    let successCount = 0;
    let failCount = 0;

    for (const taskId of selectedTasks) {
      try {
        await tasksApi.delete(taskId);
        successCount++;
      } catch (error) {
        failCount++;
        console.error(`Failed to delete task ${taskId}:`, error);
      }
    }

    setIsDeleting(false);
    setSelectedTasks(new Set());
    setIsBatchDeleteDialogOpen(false);
    queryClient.invalidateQueries({ queryKey: ["tasks"] });

    if (failCount === 0) {
      toast.success(`Successfully deleted ${successCount} task(s)`);
    } else {
      toast.warning(
        `Deletion completed: ${successCount} succeeded, ${failCount} failed`
      );
    }
  };

  const getTaskTypeLabel = (type: string) => {
    return TASK_TYPES.find((t) => t.value === type)?.label || type;
  };

  const getTaskTypeIcon = (type: string) => {
    switch (type) {
      case "ansible":
        return <FileCode className="h-4 w-4" />;
      case "python":
        return <FileText className="h-4 w-4" />;
      case "ios_command":
        return <Terminal className="h-4 w-4" />;
      default:
        return <FileCode className="h-4 w-4" />;
    }
  };

  const getTaskTypeBadgeColor = (type: string) => {
    switch (type) {
      case "ansible":
        return "border-blue-600 text-blue-600 hover:bg-blue-50";
      case "python":
        return "border-green-600 text-green-600 hover:bg-green-50";
      case "ios_command":
        return "border-amber-600 text-amber-600 hover:bg-amber-50";
      default:
        return "border-gray-500 text-gray-500 hover:bg-gray-50";
    }
  };

  if (error) {
    return (
      <div className="rounded-lg border border-destructive bg-destructive/10 p-4">
        <p className="text-sm text-destructive">Failed to load task list</p>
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
              placeholder="Search tasks..."
              className="pl-8"
              value={filters.search || ""}
              onChange={(e) => handleSearch(e.target.value)}
            />
          </div>

          {/* Task Type Filter */}
          <Select
            value={filters.task_type || "all"}
            onValueChange={handleTaskTypeFilter}
          >
            <SelectTrigger className="w-[180px]">
              <SelectValue placeholder="Task Type" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Types</SelectItem>
              {TASK_TYPES.map((type) => (
                <SelectItem key={type.value} value={type.value}>
                  {type.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          {can("task", "delete") && selectedTasks.size > 0 && (
            <Button
              variant="destructive"
              size="sm"
              onClick={handleBatchDelete}
              disabled={isDeleting}
            >
              <Trash2 className="mr-2 h-4 w-4" />
              Delete Selected ({selectedTasks.size})
            </Button>
          )}
        </div>

        {can("task", "create") && (
          <Button onClick={onCreateTask}>
            <Plus className="mr-2 h-4 w-4" />
            Create Task
          </Button>
        )}
      </div>

      {/* Table */}
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              {can("task", "delete") && (
                <TableHead className="w-12">
                  <Checkbox
                    checked={
                      data?.data &&
                      data.data.length > 0 &&
                      selectedTasks.size === data.data.length
                    }
                    onCheckedChange={handleSelectAll}
                    aria-label="Select all"
                  />
                </TableHead>
              )}
              <TableHead>Name</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Timeout</TableHead>
              <TableHead>Retry Policy</TableHead>
              <TableHead>Updated</TableHead>
              <TableHead className="w-[120px]">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={7} className="text-center">
                  Loading...
                </TableCell>
              </TableRow>
            ) : !data?.data || data.data.length === 0 ? (
              <TableRow>
                <TableCell colSpan={7} className="text-center">
                  No tasks found
                </TableCell>
              </TableRow>
            ) : (
              data.data.map((task) => (
                <TableRow
                  key={task.id}
                  className="cursor-pointer hover:bg-muted/50"
                  onClick={() => onViewTask(task)}
                >
                  {can("task", "delete") && (
                    <TableCell onClick={(e) => e.stopPropagation()}>
                      <Checkbox
                        checked={selectedTasks.has(task.id)}
                        onCheckedChange={(checked) =>
                          handleSelectTask(task.id, checked as boolean)
                        }
                        aria-label={`Select ${task.name}`}
                      />
                    </TableCell>
                  )}
                  <TableCell className="font-medium">
                    <div className="flex items-center gap-2">
                      {getTaskTypeIcon(task.task_type)}
                      {task.name}
                      {task.script_id && (
                        <Badge
                          variant="outline"
                          className="text-[10px] h-5 px-1"
                        >
                          Library
                        </Badge>
                      )}
                    </div>
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={getTaskTypeBadgeColor(task.task_type)}
                    >
                      {getTaskTypeLabel(task.task_type)}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <span className="text-sm text-muted-foreground">
                      {task.timeout}s
                    </span>
                  </TableCell>
                  <TableCell>
                    {task.retry_policy ? (
                      <span className="text-sm text-muted-foreground">
                        Max: {task.retry_policy.max_retries || 0}, Interval:{" "}
                        {task.retry_policy.interval || 0}s
                      </span>
                    ) : (
                      <span className="text-sm text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell>
                    <span className="text-sm text-muted-foreground">
                      {formatDistanceToNow(new Date(task.updated_at), {
                        addSuffix: true,
                      })}
                    </span>
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center justify-start gap-1">
                      <TooltipProvider>
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-8 w-8 text-muted-foreground hover:text-primary"
                              onClick={(e) => {
                                e.stopPropagation();
                                onExecuteTask(task);
                              }}
                            >
                              <Play className="h-4 w-4" />
                              <span className="sr-only">Execute</span>
                            </Button>
                          </TooltipTrigger>
                          <TooltipContent>Execute Task</TooltipContent>
                        </Tooltip>

                        <Tooltip>
                          <TooltipTrigger asChild>
                            <Button
                              variant="ghost"
                              size="icon"
                              className="h-8 w-8 text-muted-foreground hover:text-primary"
                              onClick={(e) => {
                                e.stopPropagation();
                                onScheduleTask(task);
                              }}
                            >
                              <Calendar className="h-4 w-4" />
                              <span className="sr-only">Schedule</span>
                            </Button>
                          </TooltipTrigger>
                          <TooltipContent>Schedule Task</TooltipContent>
                        </Tooltip>

                        {can("task", "update") && (
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <Button
                                variant="ghost"
                                size="icon"
                                className="h-8 w-8 text-muted-foreground hover:text-primary"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  onEditTask(task);
                                }}
                              >
                                <Edit className="h-4 w-4" />
                                <span className="sr-only">Edit</span>
                              </Button>
                            </TooltipTrigger>
                            <TooltipContent>Edit Task</TooltipContent>
                          </Tooltip>
                        )}
                      </TooltipProvider>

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
                              onViewTask(task);
                            }}
                          >
                            <Eye className="mr-2 h-4 w-4" />
                            View Details
                          </DropdownMenuItem>
                          {can("task", "delete") && (
                            <>
                              <DropdownMenuSeparator />
                              <DropdownMenuItem
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleDelete(task);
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
                    </div>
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
          noun="tasks"
        />
      )}

      {/* Delete Confirmation Dialog */}
      <DeleteConfirmationDialog
        open={!!taskToDelete}
        onOpenChange={(open) => !open && setTaskToDelete(null)}
        onConfirm={confirmDelete}
        title="Confirm Delete Task"
        description={
          <>
            Are you sure you want to delete task <strong>&quot;{taskToDelete?.name}&quot;</strong>?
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
        title="Confirm Delete Selected Tasks"
        description={
          <>
            Are you sure you want to delete <strong>{selectedTasks.size}</strong>{" "}
            selected tasks?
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
