"use client";

import { useQuery } from "@tanstack/react-query";
import { usersApi } from "@/lib/api/users";
import type { User } from "@/types/user";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { format } from "date-fns";
import { Shield, Mail, Calendar, Clock, UserCheck, UserX } from "lucide-react";

interface UserDetailDialogProps {
  user: User | null;
  open: boolean;
  onClose: () => void;
}

export function UserDetailDialog({
  user,
  open,
  onClose,
}: UserDetailDialogProps) {
  // Fetch detailed user info
  const { data: detailedUser, isLoading } = useQuery({
    queryKey: ["user", user?.id],
    queryFn: () => usersApi.get(user!.id),
    enabled: !!user && open,
  });

  const displayUser = detailedUser || user;

  if (!displayUser) {
    return null;
  }

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="sm:max-w-[600px]">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            {displayUser.username}
            {displayUser.is_superuser && (
              <Shield className="h-5 w-5 text-yellow-500" />
            )}
          </DialogTitle>
          <DialogDescription>User Details</DialogDescription>
        </DialogHeader>

        {isLoading ? (
          <div className="py-8 text-center text-muted-foreground">
            Loading...
          </div>
        ) : (
          <div className="space-y-4">
            {/* Basic Info */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Basic Information</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex items-center gap-2">
                  <Mail className="h-4 w-4 text-muted-foreground" />
                  <span className="text-sm font-medium">Email:</span>
                  <span className="text-sm text-muted-foreground">
                    {displayUser.email}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  {displayUser.is_active ? (
                    <UserCheck className="h-4 w-4 text-green-500" />
                  ) : (
                    <UserX className="h-4 w-4 text-gray-500" />
                  )}
                  <span className="text-sm font-medium">Status:</span>
                  <Badge
                    variant={displayUser.is_active ? "default" : "secondary"}
                    className={
                      displayUser.is_active
                        ? "bg-green-500 hover:bg-green-600"
                        : "bg-gray-500 hover:bg-gray-600"
                    }
                  >
                    {displayUser.is_active ? "Active" : "Inactive"}
                  </Badge>
                </div>

                {displayUser.is_superuser && (
                  <div className="flex items-center gap-2">
                    <Shield className="h-4 w-4 text-yellow-500" />
                    <span className="text-sm font-medium">Privileges:</span>
                    <Badge variant="outline" className="border-yellow-500">
                      Administrator
                    </Badge>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Roles */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Roles</CardTitle>
              </CardHeader>
              <CardContent>
                {displayUser.roles && displayUser.roles.length > 0 ? (
                  <div className="flex flex-wrap gap-2">
                    {displayUser.roles.map((role) => (
                      <Badge key={role.id} variant="outline">
                        {role.name}
                      </Badge>
                    ))}
                  </div>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    No roles assigned to this user
                  </p>
                )}
              </CardContent>
            </Card>

            {/* Timestamps */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Time Information</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex items-center gap-2">
                  <Calendar className="h-4 w-4 text-muted-foreground" />
                  <span className="text-sm font-medium">Created At:</span>
                  <span className="text-sm text-muted-foreground">
                    {format(
                      new Date(displayUser.created_at),
                      "yyyy-MM-dd HH:mm:ss"
                    )}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <Clock className="h-4 w-4 text-muted-foreground" />
                  <span className="text-sm font-medium">Last Login:</span>
                  <span className="text-sm text-muted-foreground">
                    {displayUser.last_login
                      ? format(
                          new Date(displayUser.last_login),
                          "yyyy-MM-dd HH:mm:ss"
                        )
                      : "Never logged in"}
                  </span>
                </div>
              </CardContent>
            </Card>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
