import { useState } from "react";
import { Script } from "@/types/script";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { MoreHorizontal, Pencil, Trash2, FileCode, Play } from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { DeleteConfirmationDialog } from "@/components/common/DeleteConfirmationDialog";
import { PaginationFooter } from "@/components/ui/pagination-footer";

import { cn } from "@/lib/utils";
import { usePermissions } from "@/hooks/usePermissions";

export interface ScriptListProps {
  scripts: Script[];
  isLoading: boolean;
  onEdit: (script: Script) => void;
  onDelete: (script: Script) => void;
  onRun: (script: Script) => void;
  currentUserId?: string;
  isAdmin?: boolean;
  selectedIds: Set<string>;
  onSelectedIdsChange: (ids: Set<string>) => void;
  pagination?: {
    page: number;
    page_size: number;
    total: number;
    total_pages: number;
  };
  onPageChange?: (page: number) => void;
  onPageSizeChange?: (pageSize: number) => void;
}

export function ScriptList({
  scripts,
  isLoading,
  onEdit,
  onDelete,
  onRun,
  currentUserId,
  isAdmin = false,
  selectedIds,
  onSelectedIdsChange,
  pagination,
  onPageChange,
  onPageSizeChange,
}: ScriptListProps) {
  const { can } = usePermissions();
  const [scriptToDelete, setScriptToDelete] = useState<Script | null>(null);

  // Helper to check if a script can be deleted by the current user
  const canDeleteScript = (script: Script) => {
    return isAdmin || (currentUserId && script.created_by === currentUserId);
  };

  // Helper to check if a script can be edited by the current user
  const canEditScript = (script: Script) => {
    return isAdmin || (currentUserId && script.created_by === currentUserId);
  };

  const toggleSelectAll = () => {
    // Only select scripts that can be deleted
    const deletableScripts = scripts.filter(canDeleteScript);

    if (
      selectedIds.size === deletableScripts.length &&
      deletableScripts.length > 0
    ) {
      onSelectedIdsChange(new Set());
    } else {
      onSelectedIdsChange(new Set(deletableScripts.map((s) => s.id)));
    }
  };

  const toggleSelect = (id: string) => {
    const newSelected = new Set(selectedIds);
    if (newSelected.has(id)) {
      newSelected.delete(id);
    } else {
      newSelected.add(id);
    }
    onSelectedIdsChange(newSelected);
  };

  if (isLoading) {
    return <div className="p-8 text-center">Loading scripts...</div>;
  }

  if (scripts.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center rounded-md border border-dashed p-8 text-center animate-in fade-in-50">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-primary/10">
          <FileCode className="h-6 w-6 text-primary" />
        </div>
        <h3 className="mt-4 text-lg font-semibold">No scripts found</h3>
        <p className="mb-4 mt-2 text-sm text-muted-foreground">
          Upload or create a new script to get started.
        </p>
      </div>
    );
  }

  // Calculate how many deletable scripts are currently visible
  const deletableScriptCount = scripts.filter(canDeleteScript).length;
  const isAllDeletableSelected =
    deletableScriptCount > 0 && selectedIds.size === deletableScriptCount;

  return (
    <div className="space-y-4">
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              {can("script", "delete") && (
                <TableHead className="w-[50px]">
                  <Checkbox
                    checked={isAllDeletableSelected}
                    onCheckedChange={toggleSelectAll}
                    disabled={deletableScriptCount === 0}
                    aria-label="Select all deletable"
                  />
                </TableHead>
              )}
              <TableHead>Name</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Tags</TableHead>
              <TableHead>Created By</TableHead>
              <TableHead>Updated By</TableHead>
              <TableHead>Updated</TableHead>
              <TableHead className="w-[120px]">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {scripts.map((script) => {
              const isDeletable = canDeleteScript(script);
              return (
                <TableRow
                  key={script.id}
                  className={cn(
                    canEditScript(script) && "cursor-pointer hover:bg-muted/50"
                  )}
                  onClick={() => {
                    // Don't trigger if selecting text
                    if (window.getSelection()?.toString()) return;
                    if (canEditScript(script)) {
                      onEdit(script);
                    }
                  }}
                >
                  {can("script", "delete") && (
                    <TableCell onClick={(e) => e.stopPropagation()}>
                      <Checkbox
                        checked={selectedIds.has(script.id)}
                        onCheckedChange={() => toggleSelect(script.id)}
                        disabled={!isDeletable}
                        aria-label={`Select ${script.name}`}
                      />
                    </TableCell>
                  )}
                  <TableCell className="font-medium">
                    <div className="flex flex-col">
                      <span>{script.name}</span>
                      {script.description && (
                        <span className="text-xs text-muted-foreground truncate max-w-[300px]">
                          {script.description}
                        </span>
                      )}
                    </div>
                  </TableCell>
                  <TableCell>
                    <Badge 
                      variant="outline" 
                      className={cn(
                        "capitalize",
                        script.script_type === "python" && "border-green-600 text-green-600 hover:bg-green-50",
                        script.script_type === "ansible" && "border-blue-600 text-blue-600 hover:bg-blue-50",
                        script.script_type === "ios_command" && "border-amber-600 text-amber-600 hover:bg-amber-50"
                      )}
                    >
                      {script.script_type}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-wrap gap-1">
                      {script.tags.slice(0, 3).map((tag) => (
                        <Badge
                          key={tag}
                          variant="secondary"
                          className="text-xs"
                        >
                          {tag}
                        </Badge>
                      ))}
                      {script.tags.length > 3 && (
                        <Badge variant="secondary" className="text-xs">
                          +{script.tags.length - 3}
                        </Badge>
                      )}
                    </div>
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-col">
                      <span className="text-sm">
                        {script.creator?.username || "Unknown"}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {script.creator?.email}
                      </span>
                    </div>
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-col">
                      <span className="text-sm">
                        {script.updater?.username || "-"}
                      </span>
                      {script.updater?.email && (
                        <span className="text-xs text-muted-foreground">
                          {script.updater.email}
                        </span>
                      )}
                    </div>
                  </TableCell>
                  <TableCell className="text-muted-foreground text-sm">
                    {formatDistanceToNow(new Date(script.updated_at), {
                      addSuffix: true,
                    })}
                  </TableCell>
                  <TableCell onClick={(e) => e.stopPropagation()}>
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
                                onRun(script);
                              }}
                            >
                              <Play className="h-4 w-4" />
                              <span className="sr-only">Run Task</span>
                            </Button>
                          </TooltipTrigger>
                          <TooltipContent>Run Task</TooltipContent>
                        </Tooltip>

                        {can("script", "update") && (
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <Button
                                variant="ghost"
                                size="icon"
                                className="h-8 w-8 text-muted-foreground hover:text-primary"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  onEdit(script);
                                }}
                                disabled={
                                  !isAdmin && currentUserId !== script.created_by
                                }
                              >
                                <Pencil className="h-4 w-4" />
                                <span className="sr-only">Edit Script</span>
                              </Button>
                            </TooltipTrigger>
                            <TooltipContent>Edit Script</TooltipContent>
                          </Tooltip>
                        )}
                      </TooltipProvider>

                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button variant="ghost" className="h-8 w-8 p-0">
                            <span className="sr-only">Open menu</span>
                            <MoreHorizontal className="h-4 w-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuLabel>Actions</DropdownMenuLabel>
                          {can("script", "delete") && (
                            <DropdownMenuItem
                              onClick={() => setScriptToDelete(script)}
                              disabled={
                                !isAdmin && currentUserId !== script.created_by
                              }
                              className="text-red-600 focus:text-red-600"
                            >
                              <Trash2 className="mr-2 h-4 w-4" />
                              Delete
                            </DropdownMenuItem>
                          )}
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>

      {/* Pagination Footer */}
      {pagination && onPageChange && (
        <PaginationFooter
          page={pagination.page}
          pageSize={pagination.page_size}
          total={pagination.total}
          totalPages={pagination.total_pages}
          onPageChange={onPageChange}
          onPageSizeChange={onPageSizeChange}
          noun="scripts"
        />
      )}

      {/* Delete Confirmation Dialog */}
      <DeleteConfirmationDialog
        open={!!scriptToDelete}
        onOpenChange={(open) => !open && setScriptToDelete(null)}
        onConfirm={() => {
          if (scriptToDelete) {
            onDelete(scriptToDelete);
            setScriptToDelete(null);
          }
        }}
        title="Confirm Delete Script"
        description={
          <>
            Are you sure you want to delete script{" "}
            <strong>&quot;{scriptToDelete?.name}&quot;</strong>?
            <br />
            <br />
            This action cannot be undone.
          </>
        }
        isDeleting={isLoading}
      />

    </div>
  );
}
