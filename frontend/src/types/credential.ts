// Credential 資料結構
export interface Credential {
  id: string;
  name: string;
  credential_type: string;
  username?: string;
  // 敏感資料已遮罩
  password_masked?: string;
  ssh_key_masked?: string;
  api_token_masked?: string;
  metadata?: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

// Credential List Filters
export interface CredentialFilters {
  search?: string;
  credential_type?: string;
  page?: number;
  page_size?: number;
}

// Create Credential Request
export interface CreateCredentialRequest {
  name: string;
  credential_type: string;
  username?: string;
  password?: string;
  ssh_key?: string;
  api_token?: string;
  metadata?: Record<string, unknown>;
}

// Update Credential Request
export interface UpdateCredentialRequest {
  name?: string;
  credential_type?: string;
  username?: string;
  password?: string;
  ssh_key?: string;
  api_token?: string;
  metadata?: Record<string, unknown>;
}

// Credential Types
export const CREDENTIAL_TYPES = [
  { value: "ssh_password", label: "SSH Password" },
  { value: "ssh_key", label: "SSH Key" },
  { value: "api_token", label: "API Token" },
  { value: "username_password", label: "Username/Password" },
  { value: "other", label: "Other" },
] as const;

// Credential Associations - 關聯的 groups 和 devices
export interface CredentialAssociationGroup {
  id: string;
  name: string;
  description?: string;
  device_count: number;
  group_type: string; // "site" | "region" | "manual"
  region?: string;
  site_id?: string;
}

export interface CredentialAssociationDevice {
  id: string;
  hostname: string;
  ip_address: string;
  site_id?: string;
  region?: string;
  is_active: boolean;
}

export interface CredentialAssociations {
  credential: Credential;
  groups: CredentialAssociationGroup[];
  direct_devices: CredentialAssociationDevice[];
  summary: {
    total_groups: number;
    total_direct_devices: number;
    total_devices_via_groups: number;
  };
}
