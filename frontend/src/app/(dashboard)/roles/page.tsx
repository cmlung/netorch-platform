"use client";

import { useState } from "react";
import { useUser } from "@/hooks/useAuth";
import { usePermissions } from "@/hooks/usePermissions";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { toast } from "sonner";
import { RoleList } from "@/components/roles/RoleList";
import { RoleForm } from "@/components/roles/RoleForm";
import { RoleDetailDialog } from "@/components/roles/RoleDetailDialog";
import { AssignPermissionsDialog } from "@/components/roles/AssignPermissionsDialog";
import type { Role } from "@/types/auth";

export default function RolesPage() {
  const user = useUser();
  const { can } = usePermissions();
  const router = useRouter();

  // Dialog states
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [detailDialogOpen, setDetailDialogOpen] = useState(false);
  const [assignPermissionsDialogOpen, setAssignPermissionsDialogOpen] =
    useState(false);
  const [selectedRole, setSelectedRole] = useState<Role | null>(null);

  // Permission-based page guard (D-11, D-13)
  useEffect(() => {
    if (user && !can("role", "read")) {
      toast.error("You do not have permission to access this page");
      router.replace("/dashboard");
    }
  }, [user, can, router]);

  if (!user || !can("role", "read")) {
    return null;
  }

  const handleCreateRole = () => {
    setSelectedRole(null);
    setCreateDialogOpen(true);
  };

  const handleEditRole = (role: Role) => {
    setSelectedRole(role);
    setEditDialogOpen(true);
  };

  const handleViewRole = (role: Role) => {
    setSelectedRole(role);
    setDetailDialogOpen(true);
  };

  const handleAssignPermissions = (role: Role) => {
    setSelectedRole(role);
    setAssignPermissionsDialogOpen(true);
  };

  return (
    <div className="container py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Role & Permission Management</h1>
        <p className="text-muted-foreground mt-2">
          Manage roles and permissions
        </p>
      </div>

      <RoleList
        onCreateRole={handleCreateRole}
        onEditRole={handleEditRole}
        onViewRole={handleViewRole}
        onAssignPermissions={handleAssignPermissions}
      />

      {/* Create Role Dialog */}
      <RoleForm
        open={createDialogOpen}
        onClose={() => setCreateDialogOpen(false)}
      />

      {/* Edit Role Dialog */}
      <RoleForm
        role={selectedRole}
        open={editDialogOpen}
        onClose={() => {
          setEditDialogOpen(false);
          setSelectedRole(null);
        }}
      />

      {/* Role Detail Dialog */}
      <RoleDetailDialog
        role={selectedRole}
        open={detailDialogOpen}
        onClose={() => {
          setDetailDialogOpen(false);
          setSelectedRole(null);
        }}
      />

      {/* Assign Permissions Dialog */}
      <AssignPermissionsDialog
        role={selectedRole}
        open={assignPermissionsDialogOpen}
        onClose={() => {
          setAssignPermissionsDialogOpen(false);
          setSelectedRole(null);
        }}
      />
    </div>
  );
}
