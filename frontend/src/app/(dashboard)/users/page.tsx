"use client";

import { useState } from "react";
import { useUser } from "@/hooks/useAuth";
import { usePermissions } from "@/hooks/usePermissions";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { toast } from "sonner";
import { UserList } from "@/components/users/UserList";
import { UserForm } from "@/components/users/UserForm";
import { UserDetailDialog } from "@/components/users/UserDetailDialog";
import { AssignRolesDialog } from "@/components/users/AssignRolesDialog";
import type { User } from "@/types/user";

export default function UsersPage() {
  const user = useUser();
  const { can } = usePermissions();
  const router = useRouter();

  // Dialog states
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [detailDialogOpen, setDetailDialogOpen] = useState(false);
  const [assignRolesDialogOpen, setAssignRolesDialogOpen] = useState(false);
  const [selectedUser, setSelectedUser] = useState<User | null>(null);

  // Permission-based page guard (D-11, D-13)
  useEffect(() => {
    if (user && !can("user", "read")) {
      toast.error("You do not have permission to access this page");
      router.replace("/dashboard");
    }
  }, [user, can, router]);

  if (!user || !can("user", "read")) {
    return null;
  }

  const handleCreateUser = () => {
    setSelectedUser(null);
    setCreateDialogOpen(true);
  };

  const handleEditUser = (user: User) => {
    setSelectedUser(user);
    setEditDialogOpen(true);
  };

  const handleViewUser = (user: User) => {
    setSelectedUser(user);
    setDetailDialogOpen(true);
  };

  const handleAssignRoles = (user: User) => {
    setSelectedUser(user);
    setAssignRolesDialogOpen(true);
  };

  return (
    <div className="container py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">User Management</h1>
        <p className="text-muted-foreground mt-2">
          Manage system users and permissions
        </p>
      </div>

      <UserList
        onCreateUser={handleCreateUser}
        onEditUser={handleEditUser}
        onViewUser={handleViewUser}
        onAssignRoles={handleAssignRoles}
      />

      {/* Create User Dialog */}
      <UserForm
        open={createDialogOpen}
        onClose={() => setCreateDialogOpen(false)}
      />

      {/* Edit User Dialog */}
      <UserForm
        user={selectedUser}
        open={editDialogOpen}
        onClose={() => {
          setEditDialogOpen(false);
          setSelectedUser(null);
        }}
      />

      {/* User Detail Dialog */}
      <UserDetailDialog
        user={selectedUser}
        open={detailDialogOpen}
        onClose={() => {
          setDetailDialogOpen(false);
          setSelectedUser(null);
        }}
      />

      {/* Assign Roles Dialog */}
      <AssignRolesDialog
        user={selectedUser}
        open={assignRolesDialogOpen}
        onClose={() => {
          setAssignRolesDialogOpen(false);
          setSelectedUser(null);
        }}
      />
    </div>
  );
}
