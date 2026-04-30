"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import {
  MoreHorizontal,
  Edit,
  Trash2,
  Eye,
  Search,
  Plus,
  Globe,
  Building2,
  FolderOpen,
} from "lucide-react";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import { toast } from "sonner";
import { groupsApi } from "@/lib/api/groups";
import { DeleteConfirmationDialog } from "@/components/common/DeleteConfirmationDialog";

import { GroupFormDialog } from "./GroupFormDialog";
import { DeleteGroupDialog } from "./DeleteGroupDialog";
import { PaginationFooter } from "@/components/ui/pagination-footer";
import type { DeviceGroup, GroupType } from "@/types/group";
import { formatDate } from "@/lib/utils";
import { usePermissions } from "@/hooks/usePermissions";

interface GroupListProps {
  groups: DeviceGroup[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
  isLoading: boolean;
  error: Error | null;
  onPageChange: (page: number) => void;
  onPageSizeChange?: (pageSize: number) => void;
  pageSizeOptions?: readonly number[];
  onRefresh: () => void;
  onCreateGroup: () => void;
  search: string;
  onSearch: (value: string) => void;
  activeTab: "all" | GroupType;
}

// Helper function to get group type from variables
// Logic:
// - region: group_type = 'region'
// - site: has site_id but group_type != 'region'
// - manual: no site_id and group_type != 'region'
function getGroupType(group: DeviceGroup): GroupType {
  const variables = group.variables || {};
  const groupType = variables.group_type as string | undefined;
  const siteId = variables.site_id as string | undefined;

  if (groupType === "region") {
    return "region";
  }
  if (siteId && siteId !== "") {
    return "site";
  }
  return "manual";
}

// Helper function to get group type badge
function GroupTypeBadge({ type }: { type: GroupType }) {
  switch (type) {
    case "region":
      return (
        <Badge
          variant="outline"
          className="bg-blue-500/10 text-blue-600 border-blue-500/30 gap-1"
        >
          <Globe className="h-3 w-3" />
          Region
        </Badge>
      );
    case "site":
      return (
        <Badge
          variant="outline"
          className="bg-green-500/10 text-green-600 border-green-500/30 gap-1"
        >
          <Building2 className="h-3 w-3" />
          Site
        </Badge>
      );
    case "manual":
    default:
      return (
        <Badge
          variant="outline"
          className="bg-gray-500/10 text-gray-600 border-gray-500/30 gap-1"
        >
          <FolderOpen className="h-3 w-3" />
          Manual
        </Badge>
      );
  }
}

export function GroupList({
  groups,
  total,
  page,
  pageSize,
  totalPages,
  isLoading,
  error,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions,
  onRefresh,
  onCreateGroup,
  search,
  onSearch,
  activeTab,
}: GroupListProps) {
  const { can } = usePermissions();
  const router = useRouter();
  const [editingGroup, setEditingGroup] = useState<DeviceGroup | null>(null);
  const [deletingGroup, setDeletingGroup] = useState<DeviceGroup | null>(null);
  const [selectedGroups, setSelectedGroups] = useState<Set<string>>(new Set());
  const [isBatchDeleteDialogOpen, setIsBatchDeleteDialogOpen] = useState(false);
  const [isDeletingBatch, setIsDeletingBatch] = useState(false);

  // Clear selection when pagination changes (page navigation, auto-correction, or page size change)
  useEffect(() => {
    setSelectedGroups(new Set());
  }, [page, pageSize]);

  // Show type column only in "all" tab
  const showTypeColumn = activeTab === "all";

  // Handle select all
  const handleSelectAll = (checked: boolean) => {
    if (checked) {
      setSelectedGroups(new Set(groups.map((g) => g.id)));
    } else {
      setSelectedGroups(new Set());
    }
  };

  // Handle select single group
  const handleSelectGroup = (id: string, checked: boolean) => {
    const newSelected = new Set(selectedGroups);
    if (checked) {
      newSelected.add(id);
    } else {
      newSelected.delete(id);
    }
    setSelectedGroups(newSelected);
  };

  // Handle batch delete
  const handleBatchDelete = async () => {
    setIsDeletingBatch(true);
    try {
      await Promise.all(
        Array.from(selectedGroups).map((id) => groupsApi.delete(id))
      );
      toast.success(`Successfully deleted ${selectedGroups.size} groups`);
      setSelectedGroups(new Set());
      setIsBatchDeleteDialogOpen(false);
      onRefresh();
    } catch (error) {
      toast.error("Failed to delete some groups");
      console.error(error);
    } finally {
      setIsDeletingBatch(false);
    }
  };

  if (error) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-destructive">Failed to load: {error.message}</div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header / Toolbar */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="relative w-64">
            <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search groups..."
              className="pl-8"
              value={search}
              onChange={(e) => onSearch(e.target.value)}
            />
          </div>
          {can("group", "delete") && selectedGroups.size > 0 && (
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setIsBatchDeleteDialogOpen(true)}
              disabled={isDeletingBatch}
            >
              <Trash2 className="mr-2 h-4 w-4" />
              Delete Selected ({selectedGroups.size})
            </Button>
          )}
        </div>

        {can("group", "create") && (
          <Button onClick={onCreateGroup}>
            <Plus className="mr-2 h-4 w-4" />
            Create Group
          </Button>
        )}
      </div>

      {/* Table */}
      <div className="border rounded-lg">
        <Table>
          <TableHeader>
            <TableRow>
              {can("group", "delete") && (
                <TableHead className="w-[40px]">
                  <Checkbox
                    checked={
                      groups.length > 0 && selectedGroups.size === groups.length
                    }
                    onCheckedChange={(checked) => handleSelectAll(!!checked)}
                    aria-label="Select all"
                  />
                </TableHead>
              )}
              <TableHead>Name</TableHead>
              {showTypeColumn && <TableHead>Type</TableHead>}
              <TableHead>Description</TableHead>
              <TableHead>Created</TableHead>
              <TableHead>Updated</TableHead>
              <TableHead className="w-[80px]">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={showTypeColumn ? 7 : 6} className="text-center h-24 text-muted-foreground">
                  Loading...
                </TableCell>
              </TableRow>
            ) : groups.length === 0 ? (
              <TableRow>
                <TableCell colSpan={showTypeColumn ? 7 : 6} className="text-center h-24 text-muted-foreground">
                  No groups found
                </TableCell>
              </TableRow>
            ) : (
              groups.map((group) => (
              <TableRow
                key={group.id}
                className="cursor-pointer hover:bg-muted/50"
                onClick={() => router.push(`/groups/${group.id}`)}
              >
                {can("group", "delete") && (
                  <TableCell onClick={(e) => e.stopPropagation()}>
                    <Checkbox
                      checked={selectedGroups.has(group.id)}
                      onCheckedChange={(checked) =>
                        handleSelectGroup(group.id, !!checked)
                      }
                      aria-label={`Select ${group.name}`}
                    />
                  </TableCell>
                )}
                <TableCell className="font-medium">{group.name}</TableCell>
                {showTypeColumn && (
                  <TableCell>
                    <GroupTypeBadge type={getGroupType(group)} />
                  </TableCell>
                )}
                <TableCell>
                  {group.description || (
                    <span className="text-muted-foreground">-</span>
                  )}
                </TableCell>
                <TableCell>{formatDate(group.created_at)}</TableCell>
                <TableCell>{formatDate(group.updated_at)}</TableCell>
                <TableCell onClick={(e) => e.stopPropagation()}>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="icon">
                        <MoreHorizontal className="h-4 w-4" />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem
                        onClick={() => router.push(`/groups/${group.id}`)}
                      >
                        <Eye className="mr-2 h-4 w-4" />
                        View Details
                      </DropdownMenuItem>
                      {can("group", "update") && (
                        <DropdownMenuItem onClick={() => setEditingGroup(group)}>
                          <Edit className="mr-2 h-4 w-4" />
                          Edit
                        </DropdownMenuItem>
                      )}
                      {can("group", "delete") && (
                        <DropdownMenuItem
                          onClick={() => setDeletingGroup(group)}
                          className="text-destructive"
                        >
                          <Trash2 className="mr-2 h-4 w-4" />
                          Delete
                        </DropdownMenuItem>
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

      {/* Pagination */}
      {!isLoading && (
        <PaginationFooter
          page={page}
          pageSize={pageSize}
          total={total}
          totalPages={totalPages}
          onPageChange={onPageChange}
          onPageSizeChange={onPageSizeChange}
          pageSizeOptions={pageSizeOptions}
          noun="groups"
        />
      )}

      {/* Edit Dialog */}
      {editingGroup && (
        <GroupFormDialog
          open={!!editingGroup}
          onOpenChange={(open) => !open && setEditingGroup(null)}
          group={editingGroup}
          onSuccess={() => {
            setEditingGroup(null);
            onRefresh();
          }}
        />
      )}

      {/* Delete Dialog */}
      {deletingGroup && (
        <DeleteGroupDialog
          open={!!deletingGroup}
          onOpenChange={(open) => !open && setDeletingGroup(null)}
          group={deletingGroup}
          onSuccess={() => {
            setDeletingGroup(null);
            onRefresh();
          }}
        />
      )}
      {/* Batch Delete Dialog */}
      <DeleteConfirmationDialog
        open={isBatchDeleteDialogOpen}
        onOpenChange={setIsBatchDeleteDialogOpen}
        onConfirm={handleBatchDelete}
        title="Confirm Delete Selected Groups"
        description={
          <>
            Are you sure you want to delete <strong>{selectedGroups.size}</strong>{" "}
            selected groups?
            <br />
            <br />
            This action cannot be undone. Devices in the groups will not be
            deleted, only the groups themselves will be removed.
          </>
        }
        isDeleting={isDeletingBatch}
      />
    </div>
  );
}
