// Device Group 資料結構
export interface DeviceGroup {
  id: string;
  name: string;
  description?: string;
  variables?: Record<string, unknown>;
  device_count: number;
  filtered_device_count: number | null;
  created_at: string;
  updated_at: string;
}

// Group Type (from variables.group_type)
export type GroupType = "region" | "site" | "manual";

// Group Type Counts
export interface GroupTypeCounts {
  region: number;
  site: number;
  manual: number;
  total: number;
}

// Group List Filters
export interface GroupFilters {
  search?: string;
  group_type?: GroupType;
  device_types?: string[];
  page?: number;
  page_size?: number;
}

// Create Group Request
export interface CreateGroupRequest {
  name: string;
  description?: string;
  variables?: Record<string, unknown>;
}

// Update Group Request
export interface UpdateGroupRequest {
  name?: string;
  description?: string;
  variables?: Record<string, unknown>;
}

// Add Devices to Group Request
export interface AddDevicesToGroupRequest {
  device_ids: string[];
}

// Add Devices Result
export interface AddDevicesResult {
  added_count: number;
  errors: unknown[];
}

// Remove Devices Result
export interface RemoveDevicesResult {
  removed_count: number;
  errors: unknown[];
}

// Associate Credential Request
export interface AssociateCredentialRequest {
  credential_id: string;
}
