import { Role } from "./auth";

// User 資料結構（擴展自 auth.ts 的 User）
export interface User {
  id: string;
  username: string;
  email: string;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
  last_login: string | null;
  roles?: Role[];
}

// User List Filters
export interface UserFilters {
  search?: string;
  is_active?: boolean;
  is_superuser?: boolean;
  role_id?: string;
  page?: number;
  page_size?: number;
}

// Create User Request
export interface CreateUserRequest {
  username: string;
  email: string;
  password: string;
  is_active?: boolean;
  is_superuser?: boolean;
}

// Update User Request
export interface UpdateUserRequest {
  username?: string;
  email?: string;
  is_active?: boolean;
  is_superuser?: boolean;
}

// Assign Roles Request
export interface AssignRolesRequest {
  role_ids: string[];
}

// User with Roles Response
export interface UserWithRoles extends User {
  roles: Role[];
}
