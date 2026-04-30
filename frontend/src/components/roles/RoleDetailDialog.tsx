"use client";

import { useQuery } from "@tanstack/react-query";
import { rolesApi } from "@/lib/api/roles";
import type { Role } from "@/types/auth";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { Loader2, Shield, Calendar } from "lucide-react";
import { formatDistanceToNow } from "date-fns";

interface RoleDetailDialogProps {
  role: Role | null;
  open: boolean;
  onClose: () => void;
}

export function RoleDetailDialog({
  role,
  open,
  onClose,
}: RoleDetailDialogProps) {
  // Fetch role details with permissions
  const { data: roleDetails, isLoading } = useQuery({
    queryKey: ["roles", role?.id],
    queryFn: () => rolesApi.get(role!.id),
    enabled: open && !!role,
  });

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-[600px]">
        <DialogHeader>
          <DialogTitle>Role Details</DialogTitle>
          <DialogDescription>
            View role information and permissions
          </DialogDescription>
        </DialogHeader>

        {isLoading ? (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
          </div>
        ) : roleDetails ? (
          <div className="space-y-6">
            {/* Basic Info */}
            <div className="space-y-4">
              <div>
                <label className="text-sm font-medium text-muted-foreground">
                  Role Name
                </label>
                <div className="mt-1 flex items-center gap-2">
                  <Shield className="h-4 w-4 text-primary" />
                  <p className="text-lg font-semibold">{roleDetails.name}</p>
                </div>
              </div>

              {roleDetails.description && (
                <div>
                  <label className="text-sm font-medium text-muted-foreground">
                    Description
                  </label>
                  <p className="mt-1 text-sm">{roleDetails.description}</p>
                </div>
              )}

              <div>
                <label className="text-sm font-medium text-muted-foreground">
                  Created At
                </label>
                <div className="mt-1 flex items-center gap-2 text-sm">
                  <Calendar className="h-4 w-4" />
                  {formatDistanceToNow(new Date(roleDetails.created_at), {
                    addSuffix: true,
                  })}
                </div>
              </div>
            </div>

            <Separator />

            {/* Permissions */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <label className="text-sm font-medium">Permissions</label>
                <Badge variant="outline">
                  {roleDetails.permissions?.length || 0} permission(s)
                </Badge>
              </div>

              {roleDetails.permissions && roleDetails.permissions.length > 0 ? (
                <ScrollArea className="h-[300px] rounded-md border p-4">
                  <div className="space-y-4">
                    {/* Group permissions by resource */}
                    {Object.entries(
                      roleDetails.permissions.reduce(
                        (acc, permission) => {
                          if (!acc[permission.resource]) {
                            acc[permission.resource] = [];
                          }
                          acc[permission.resource].push(permission);
                          return acc;
                        },
                        {} as Record<string, typeof roleDetails.permissions>
                      )
                    ).map(([resource, permissions]) => (
                      <div key={resource} className="space-y-2">
                        <div className="flex items-center gap-2 font-semibold text-sm">
                          <Shield className="h-4 w-4 text-primary" />
                          {resource}
                        </div>
                        <div className="space-y-1 pl-6">
                          {permissions.map((permission) => (
                            <div
                              key={permission.id}
                              className="rounded-lg border p-2 text-sm"
                            >
                              <div className="font-medium">
                                {permission.action}
                              </div>
                              {permission.description && (
                                <div className="text-muted-foreground text-xs mt-1">
                                  {permission.description}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </ScrollArea>
              ) : (
                <div className="rounded-md border p-8 text-center text-sm text-muted-foreground">
                  No permissions assigned to this role
                </div>
              )}
            </div>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
