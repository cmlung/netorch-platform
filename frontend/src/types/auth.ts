// User 資料結構
export interface User {
  id: string;
  username: string;
  email: string;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
  last_login: string | null;
  permissions: string[];
  roles?: Role[];
}

// Role 資料結構
export interface Role {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  permissions?: Permission[];
}

// Permission 資料結構
export interface Permission {
  id: string;
  resource: string;
  action: string;
  description: string | null;
}

// Role with Permissions Response
export interface RoleWithPermissions extends Role {
  permissions: Permission[];
}

// Login request
export interface LoginRequest {
  username: string; // 可以是 username 或 email
  password: string;
}

// Login response
export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in?: number;
  user: User;
  refresh_token?: string;
}

// Register request
export interface RegisterRequest {
  username: string;
  email: string;
  password: string;
}

// Change password request
export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

// Forgot password request
export interface ForgotPasswordRequest {
  email: string;
}

// Reset password request
export interface ResetPasswordRequest {
  token: string;
  new_password: string;
}
