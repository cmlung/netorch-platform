// Credential with source information
export interface CredentialWithSource {
  credential: Credential;
  source: "direct" | "inherited" | "excluded";
  source_group_id?: string;
  source_group_name?: string;
  override_reason?: string;
}

// Device 資料結構
export interface Device {
  id: string;
  hostname: string;
  ip_address: string; // IP address (IPv4/IPv6) or hostname (FQDN)
  device_type: string;
  vendor: string;
  location?: string;
  tags?: Record<string, string>;
  metadata?: Record<string, unknown>;
  site_id?: string; // Site ID from SolarWinds
  region?: string; // Region from SolarWinds custom property
  is_active: boolean;
  created_at: string;
  updated_at: string;
  credentials?: Credential[]; // Legacy format
  credentials_with_source?: CredentialWithSource[]; // New format with source info
  groups?: DeviceGroup[];
}

// Credential 資料結構
export interface Credential {
  id: string;
  name: string;
  credential_type: string;
  username?: string;
  created_at: string;
  updated_at: string;
}

// Device Group 資料結構
export interface DeviceGroup {
  id: string;
  name: string;
  description?: string;
  created_at: string;
  updated_at: string;
}

// Device List Filters
export interface DeviceFilters {
  search?: string;
  device_type?: string;
  device_types?: string[]; // multi-value filter (replaces single device_type)
  vendor?: string;
  location?: string;
  regions?: string[];
  is_active?: boolean;
  group_id?: string;
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_order?: "asc" | "desc";
}

// Create Device Request
export interface CreateDeviceRequest {
  hostname: string;
  ip_address: string; // IP address (IPv4/IPv6) or hostname (FQDN)
  device_type: string;
  vendor: string;
  location?: string;
  tags?: Record<string, string>;
  metadata?: Record<string, unknown>;
  is_active?: boolean;
}

// Update Device Request
export interface UpdateDeviceRequest {
  hostname?: string;
  ip_address?: string; // IP address (IPv4/IPv6) or hostname (FQDN)
  device_type?: string;
  vendor?: string;
  location?: string;
  tags?: Record<string, string>;
  metadata?: Record<string, unknown>;
  is_active?: boolean;
}

// Batch Create Devices Request
export interface BatchCreateDevicesRequest {
  devices: CreateDeviceRequest[];
}

// Import Devices Request
export interface ImportDevicesRequest {
  content: string;
  format: "csv" | "json";
}

// Batch Create Result
export interface BatchCreateResult {
  created: Device[];
  errors: unknown[];
  total_created: number;
  total_errors: number;
}

// Batch Delete Result
export interface BatchDeleteResult {
  deleted_count: number;
  errors: unknown[];
}

// Import Devices Response
export interface ImportDevicesResponse {
  created: Device[];
  errors: unknown[];
  total_created: number;
  total_errors: number;
}

// Test Connection Request
export interface TestConnectionRequest {
  device_id: string;
  credential_id?: string;
}

// Test Connection Response
export interface TestConnectionResponse {
  success: boolean;
  message: string;
  latency_ms?: number;
  device_info?: Record<string, unknown>;
  warnings?: string[];
  tags?: Record<string, string>;
  details?: unknown;
}

// Device Types
export const DEVICE_TYPES = [
  { value: "cisco", label: "Cisco" },
  { value: "arista", label: "Arista" },
  { value: "meraki", label: "Meraki" },
  { value: "infoblox", label: "Infoblox" },
  { value: "mist", label: "Mist AP" },
  { value: "solarwinds", label: "Solarwinds" },
  { value: "bind", label: "BIND Server" },
  { value: "other", label: "其他" },
] as const;

// Vendors
export const VENDORS = [
  { value: "cisco", label: "Cisco" },
  { value: "arista", label: "Arista Networks" },
  { value: "meraki", label: "Cisco Meraki" },
  { value: "infoblox", label: "Infoblox" },
  { value: "juniper", label: "Juniper Networks" },
  { value: "hp", label: "HP/HPE" },
  { value: "dell", label: "Dell" },
  { value: "other", label: "其他" },
] as const;
