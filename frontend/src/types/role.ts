// Role List Filters
export interface RoleFilters {
  search?: string;
  page?: number;
  page_size?: number;
}

// Create Role Request
export interface CreateRoleRequest {
  name: string;
  description?: string;
}

// Update Role Request
export interface UpdateRoleRequest {
  name?: string;
  description?: string;
}

// Assign Permissions Request
export interface AssignPermissionsRequest {
  permission_ids: string[];
}
