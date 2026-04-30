import { QueryClient, DefaultOptions } from "@tanstack/react-query";

// React Query 預設設定
const queryConfig: DefaultOptions = {
  queries: {
    // 資料保持新鮮的時間（5 分鐘）
    staleTime: 5 * 60 * 1000,
    // 快取時間（10 分鐘）
    gcTime: 10 * 60 * 1000,
    // 失敗時重試次數
    retry: 1,
    // 重試延遲（exponential backoff）
    retryDelay: (attemptIndex) => Math.min(1000 * 2 ** attemptIndex, 30000),
    // 視窗 focus 時不自動 refetch
    refetchOnWindowFocus: false,
    // 網路重連時不自動 refetch
    refetchOnReconnect: false,
    // Mount 時不自動 refetch
    refetchOnMount: false,
  },
  mutations: {
    // Mutation 失敗時重試次數
    retry: 0,
  },
};

// 建立 QueryClient instance
export const queryClient = new QueryClient({
  defaultOptions: queryConfig,
});

// Query keys - 統一管理所有 query keys
export const queryKeys = {
  // Auth
  auth: {
    me: ["auth", "me"] as const,
  },
  // Users
  users: {
    all: ["users"] as const,
    list: (filters?: unknown) => ["users", "list", filters] as const,
    detail: (id: string) => ["users", "detail", id] as const,
    roles: (id: string) => ["users", "roles", id] as const,
  },
  // Roles
  roles: {
    all: ["roles"] as const,
    list: () => ["roles", "list"] as const,
    detail: (id: string) => ["roles", "detail", id] as const,
  },
  // Permissions
  permissions: {
    all: ["permissions"] as const,
    list: () => ["permissions", "list"] as const,
    detail: (id: string) => ["permissions", "detail", id] as const,
  },
  // Devices
  devices: {
    all: ["devices"] as const,
    list: (filters?: unknown) => ["devices", "list", filters] as const,
    detail: (id: string) => ["devices", "detail", id] as const,
  },
  // Device Groups
  groups: {
    all: ["groups"] as const,
    list: () => ["groups", "list"] as const,
    detail: (id: string) => ["groups", "detail", id] as const,
    devices: (id: string) => ["groups", "devices", id] as const,
  },
  // Credentials
  credentials: {
    all: ["credentials"] as const,
    list: () => ["credentials", "list"] as const,
    detail: (id: string) => ["credentials", "detail", id] as const,
  },
  // API Keys
  apiKeys: {
    all: ["apiKeys"] as const,
    list: () => ["apiKeys", "list"] as const,
    detail: (id: string) => ["apiKeys", "detail", id] as const,
  },
  // Tasks
  tasks: {
    all: ["tasks"] as const,
    list: () => ["tasks", "list"] as const,
    detail: (id: string) => ["tasks", "detail", id] as const,
    targets: (id: string) => ["tasks", "targets", id] as const,
  },
  // Executions
  executions: {
    all: ["executions"] as const,
    list: (filters?: unknown) => ["executions", "list", filters] as const,
    detail: (id: string) => ["executions", "detail", id] as const,
    logs: (id: string) => ["executions", "logs", id] as const,
  },
  // Audit Logs
  auditLogs: {
    all: ["auditLogs"] as const,
    list: (filters?: unknown) => ["auditLogs", "list", filters] as const,
    detail: (id: string) => ["auditLogs", "detail", id] as const,
  },
  // Templates
  templates: {
    all: ["templates"] as const,
    list: () => ["templates", "list"] as const,
    detail: (id: string) => ["templates", "detail", id] as const,
  },
};
