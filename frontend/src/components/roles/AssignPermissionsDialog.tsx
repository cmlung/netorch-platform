"use client";

import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { rolesApi } from "@/lib/api/roles";
import { permissionsApi } from "@/lib/api/permissions";
import type { Role, Permission } from "@/types/auth";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { toast } from "sonner";
import { Loader2, Search, Shield } from "lucide-react";

interface AssignPermissionsDialogProps {
  role: Role | null;
  open: boolean;
  onClose: () => void;
}

export function AssignPermissionsDialog({
  role,
  open,
  onClose,
}: AssignPermissionsDialogProps) {
  const queryClient = useQueryClient();
  const [selectedPermissions, setSelectedPermissions] = useState<Set<string>>(
    new Set()
  );
  const [searchQuery, setSearchQuery] = useState("");

  // Fetch all permissions (Backend limits page_size to max 100)
  const { data: permissionsData, isLoading: isLoadingPermissions } = useQuery({
    queryKey: ["permissions", { page: 1, page_size: 100 }],
    queryFn: () => permissionsApi.list({ page: 1, page_size: 100 }),
    enabled: open,
  });

  // Fetch role's current permissions
  const { data: rolePermissions, isLoading: isLoadingRolePermissions } =
    useQuery({
      queryKey: ["roles", role?.id, "permissions"],
      queryFn: () => rolesApi.getPermissions(role!.id),
      enabled: open && !!role,
    });

  // Initialize selected permissions when role permissions are loaded
  useEffect(() => {
    if (rolePermissions) {
      setSelectedPermissions(new Set(rolePermissions.map((p) => p.id)));
    }
  }, [rolePermissions]);

  // Assign permissions mutation
  const assignMutation = useMutation({
    mutationFn: ({
      roleId,
      permissionIds,
    }: {
      roleId: string;
      permissionIds: string[];
    }) => rolesApi.assignPermissions(roleId, { permission_ids: permissionIds }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["roles"] });
      queryClient.invalidateQueries({
        queryKey: ["roles", role?.id, "permissions"],
      });
      toast.success("Permissions updated successfully");
      onClose();
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to update permissions");
    },
  });

  const handleTogglePermission = (permissionId: string) => {
    const newSelected = new Set(selectedPermissions);
    if (newSelected.has(permissionId)) {
      newSelected.delete(permissionId);
    } else {
      newSelected.add(permissionId);
    }
    setSelectedPermissions(newSelected);
  };

  const handleSelectAll = () => {
    if (filteredPermissions) {
      setSelectedPermissions(new Set(filteredPermissions.map((p) => p.id)));
    }
  };

  const handleDeselectAll = () => {
    setSelectedPermissions(new Set());
  };

  const handleSave = () => {
    if (role) {
      assignMutation.mutate({
        roleId: role.id,
        permissionIds: Array.from(selectedPermissions),
      });
    }
  };

  const isLoading = isLoadingPermissions || isLoadingRolePermissions;

  // Filter permissions by search query
  const filteredPermissions = permissionsData?.data.filter((permission) => {
    const query = searchQuery.toLowerCase();
    return (
      permission.resource.toLowerCase().includes(query) ||
      permission.action.toLowerCase().includes(query) ||
      permission.description?.toLowerCase().includes(query)
    );
  });

  // Group permissions by resource
  const groupedPermissions = filteredPermissions?.reduce(
    (acc, permission) => {
      if (!acc[permission.resource]) {
        acc[permission.resource] = [];
      }
      acc[permission.resource].push(permission);
      return acc;
    },
    {} as Record<string, Permission[]>
  );

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-[700px]">
        <DialogHeader>
          <DialogTitle>Manage Role Permissions</DialogTitle>
          <DialogDescription>
            Assign permissions to role <strong>{role?.name}</strong>
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {/* Search and Stats */}
          <div className="flex items-center justify-between gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Search permissions..."
                className="pl-8"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>
            <Badge variant="outline">
              Selected {selectedPermissions.size} /{" "}
              {permissionsData?.data.length || 0}
            </Badge>
          </div>

          {/* Select All / Deselect All */}
          <div className="flex gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleSelectAll}
              disabled={isLoading}
            >
              Select All
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleDeselectAll}
              disabled={isLoading}
            >
              Deselect All
            </Button>
          </div>

          {/* Permissions List */}
          <ScrollArea className="h-[400px] rounded-md border p-4">
            {isLoading ? (
              <div className="flex items-center justify-center py-8">
                <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
              </div>
            ) : !groupedPermissions ||
              Object.keys(groupedPermissions).length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                No permissions found
              </div>
            ) : (
              <div className="space-y-6">
                {Object.entries(groupedPermissions).map(
                  ([resource, permissions]) => (
                    <div key={resource} className="space-y-3">
                      <div className="flex items-center gap-2 font-semibold text-sm">
                        <Shield className="h-4 w-4 text-primary" />
                        {resource}
                      </div>
                      <div className="space-y-2 pl-6">
                        {permissions.map((permission) => (
                          <div
                            key={permission.id}
                            className="flex items-start space-x-3 rounded-lg border p-3 hover:bg-muted/50"
                          >
                            <Checkbox
                              id={permission.id}
                              checked={selectedPermissions.has(permission.id)}
                              onCheckedChange={() =>
                                handleTogglePermission(permission.id)
                              }
                            />
                            <div className="flex-1 space-y-1">
                              <label
                                htmlFor={permission.id}
                                className="text-sm font-medium leading-none cursor-pointer"
                              >
                                {permission.action}
                              </label>
                              {permission.description && (
                                <p className="text-sm text-muted-foreground">
                                  {permission.description}
                                </p>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )
                )}
              </div>
            )}
          </ScrollArea>
        </div>

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            disabled={assignMutation.isPending}
          >
            Cancel
          </Button>
          <Button
            type="button"
            onClick={handleSave}
            disabled={assignMutation.isPending}
          >
            {assignMutation.isPending && (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            )}
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
