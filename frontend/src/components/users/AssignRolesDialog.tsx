"use client";

import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { usersApi } from "@/lib/api/users";
import { rolesApi } from "@/lib/api/roles";
import type { User } from "@/types/user";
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
import { Label } from "@/components/ui/label";
import { toast } from "sonner";
import { Shield } from "lucide-react";

interface AssignRolesDialogProps {
  user: User | null;
  open: boolean;
  onClose: () => void;
}

export function AssignRolesDialog({
  user,
  open,
  onClose,
}: AssignRolesDialogProps) {
  const queryClient = useQueryClient();
  const [selectedRoleIds, setSelectedRoleIds] = useState<string[]>([]);

  // Fetch all roles (Backend limits page_size to max 100)
  const { data: rolesData, isLoading: rolesLoading } = useQuery({
    queryKey: ["roles", { page: 1, page_size: 100 }],
    queryFn: () => rolesApi.list({ page: 1, page_size: 100 }),
  });

  const allRoles = rolesData?.data || [];

  // Fetch user's current roles
  const { data: userRoles, isLoading: userRolesLoading } = useQuery({
    queryKey: ["user-roles", user?.id],
    queryFn: () => usersApi.getRoles(user!.id),
    enabled: !!user && open,
  });

  // Initialize selected roles when user roles are loaded
  useEffect(() => {
    if (userRoles) {
      setSelectedRoleIds(userRoles.map((role) => role.id));
    }
  }, [userRoles]);

  // Reset selected roles when dialog closes
  useEffect(() => {
    if (!open) {
      setSelectedRoleIds([]);
    }
  }, [open]);

  // Assign roles mutation
  const assignRolesMutation = useMutation({
    mutationFn: ({ userId, roleIds }: { userId: string; roleIds: string[] }) =>
      usersApi.assignRoles(userId, { role_ids: roleIds }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
      queryClient.invalidateQueries({ queryKey: ["user", user?.id] });
      queryClient.invalidateQueries({ queryKey: ["user-roles", user?.id] });
      toast.success("Roles updated successfully");
      onClose();
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to update roles");
    },
  });

  const handleToggleRole = (roleId: string) => {
    setSelectedRoleIds((prev) =>
      prev.includes(roleId)
        ? prev.filter((id) => id !== roleId)
        : [...prev, roleId]
    );
  };

  const handleSubmit = () => {
    if (!user) return;
    assignRolesMutation.mutate({ userId: user.id, roleIds: selectedRoleIds });
  };

  if (!user) {
    return null;
  }

  const isLoading = rolesLoading || userRolesLoading;

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-[500px]">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Shield className="h-5 w-5" />
            Assign Roles
          </DialogTitle>
          <DialogDescription>
            Select roles for user <strong>{user.username}</strong>
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {isLoading ? (
            <div className="py-8 text-center text-muted-foreground">
              Loading...
            </div>
          ) : allRoles && allRoles.length > 0 ? (
            <div className="space-y-3">
              {allRoles.map((role) => (
                <div
                  key={role.id}
                  className="flex items-start space-x-3 rounded-lg border p-4 hover:bg-muted/50"
                >
                  <Checkbox
                    id={role.id}
                    checked={selectedRoleIds.includes(role.id)}
                    onCheckedChange={() => handleToggleRole(role.id)}
                  />
                  <div className="flex-1 space-y-1">
                    <Label
                      htmlFor={role.id}
                      className="cursor-pointer font-medium"
                    >
                      {role.name}
                    </Label>
                    {role.description && (
                      <p className="text-sm text-muted-foreground">
                        {role.description}
                      </p>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="py-8 text-center text-muted-foreground">
              No roles available
            </div>
          )}
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            onClick={handleSubmit}
            disabled={assignRolesMutation.isPending || isLoading}
          >
            {assignRolesMutation.isPending ? "Processing..." : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
