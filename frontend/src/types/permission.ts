// Permission List Filters
export interface PermissionFilters {
  resource?: string;
  action?: string;
  page?: number;
  page_size?: number;
}

// Create Permission Request
export interface CreatePermissionRequest {
  resource: string;
  action: string;
  description?: string;
}

// Update Permission Request
export interface UpdatePermissionRequest {
  resource?: string;
  action?: string;
  description?: string;
}
