import axios, {
  AxiosError,
  AxiosInstance,
  AxiosRequestConfig,
  AxiosResponse,
} from "axios";

// API 基礎設定
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// In-memory token storage (legacy compatibility only)
let accessTokenMemory: string | null = null;

// API Response 格式
export interface ApiResponse<T = unknown> {
  success: boolean;
  data?: T;
  message?: string;
  error?: {
    code: string;
    message: string;
    details?: unknown;
    request_id?: string;
  };
  detail?: string | unknown;
}

// Pagination Response 格式
export interface PaginatedResponse<T = unknown> {
  success: boolean;
  data: T[];
  pagination: {
    page: number;
    page_size: number;
    total: number;
    total_pages: number;
  };
}

// 建立 axios instance
const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

// Token 管理函數（保留舊介面，避免既有程式崩潰）
export const tokenManager = {
  getToken: (): string | null => accessTokenMemory,
  setToken: (token: string): void => {
    accessTokenMemory = token;
  },
  getRefreshToken: (): string | null => null,
  setRefreshToken: (): void => {},
  clearTokens: (): void => {
    accessTokenMemory = null;
  },
};

const isAuthRoute = (url?: string) =>
  !!url &&
  ["/auth/login", "/auth/register", "/auth/forgot-password", "/auth/reset-password", "/auth/refresh"].some(
    (route) => url.includes(route)
  );

// Request interceptor - 優先使用 HttpOnly cookie，僅保留 legacy Bearer fallback
apiClient.interceptors.request.use(
  (config) => {
    const token = tokenManager.getToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// ────────────────────────────────────────────────
// Session refresh — single coordination point
// ────────────────────────────────────────────────
// Promise dedup: 所有 401 caller 共用同一次 refresh，不會重複呼叫 /auth/refresh。
// axios interceptor 與 streamFetch 共用同一個 refreshSession()。
let refreshPromise: Promise<boolean> | null = null;

/**
 * Attempt to refresh the session. Returns true on success.
 *
 * If a refresh is already in-flight, returns the same Promise — callers
 * share one /auth/refresh call regardless of whether they use axios or fetch.
 */
async function refreshSession(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    try {
      const resp = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
      });
      if (!resp.ok) return false;
      const data = await resp.json();
      if (data.access_token) tokenManager.setToken(data.access_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

/**
 * Handle unrecoverable session expiry: best-effort logout + redirect.
 */
function handleSessionExpired(): void {
  fetch(`${API_BASE_URL}/auth/logout`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
  }).catch(() => {});

  tokenManager.clearTokens();
  if (typeof window !== "undefined") {
    localStorage.removeItem("auth-storage");
    window.location.href = "/login";
  }
}

// Response interceptor - 處理錯誤和 cookie-based session refresh
apiClient.interceptors.response.use(
  (response: AxiosResponse) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as AxiosRequestConfig & {
      _retry?: boolean;
    };

    if (isAuthRoute(originalRequest?.url)) {
      return Promise.reject(error);
    }

    if (error.response?.status === 401 && !originalRequest?._retry) {
      originalRequest._retry = true;

      const ok = await refreshSession();
      if (ok) {
        return apiClient(originalRequest);
      }

      handleSessionExpired();
      return Promise.reject(error);
    }

    return Promise.reject(error);
  }
);

// API 錯誤處理 helper
interface ApiErrorResult {
  message: string;
  requestId?: string;
}

export const handleApiError = (error: unknown): ApiErrorResult => {
  // Idempotent: if already processed (plain object with message string),
  // return as-is to avoid losing the original message on double calls.
  if (
    typeof error === "object" &&
    error !== null &&
    !(error instanceof Error) &&
    "message" in error &&
    typeof (error as Record<string, unknown>).message === "string"
  ) {
    return error as ApiErrorResult;
  }

  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<ApiResponse>;
    let message = "發生未知錯誤";
    let requestId = axiosError.response?.headers?.["x-request-id"];

    // 檢查是否有 API response error
    if (axiosError.response?.data?.error) {
      message = axiosError.response.data.error.message;
      if (axiosError.response.data.error.request_id) {
        requestId = axiosError.response.data.error.request_id; // 優先使用 body 中的 request_id
      }
    }
    // 檢查是否有 response message
    else if (axiosError.response?.data?.message) {
      message = axiosError.response.data.message;
    }
    // 檢查是否有 FastAPI 的 detail 欄位（常見於 HTTPException）
    else if (axiosError.response?.data?.detail) {
      const detail = axiosError.response.data.detail;
      // detail 可能是字串或物件
      if (typeof detail === "string") {
        message = detail;
      } else if (typeof detail === "object" && detail !== null && "message" in detail) {
        message = (detail as { message: string }).message;
      }
    }
    // HTTP status code error messages
    else if (axiosError.response?.status) {
      switch (axiosError.response.status) {
        case 400:
          message = "Bad request";
          break;
        case 401:
          message = "Unauthorized, please login again";
          break;
        case 403:
          message = "Permission denied";
          break;
        case 404:
          message = "Resource not found";
          break;
        case 500:
          message = "Server error, please try again later";
          break;
        default:
          message = `Request failed (${axiosError.response.status})`;
      }
    }
    // Network error
    else if (axiosError.message === "Network Error") {
      message = "Network connection error, please check your network settings";
    }
    // Timeout
    else if (axiosError.code === "ECONNABORTED") {
      message = "Request timeout, please try again later";
    } else {
      message = axiosError.message || "Unknown error";
    }

    return { message, requestId };
  }

  // Non-Axios error
  if (error instanceof Error) {
    return { message: error.message };
  }

  return { message: "An unknown error occurred" };
};

/**
 * Authenticated fetch for streaming responses (SSE).
 *
 * Shares the SAME session refresh coordination as apiClient via
 * refreshSession() — no duplicate refresh logic.
 *
 * Returns raw Response for ReadableStream consumption.
 */
export async function streamFetch(
  path: string,
  options: RequestInit = {},
): Promise<Response> {
  const buildHeaders = (): Headers => {
    const headers = new Headers(options.headers);
    if (!headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const token = tokenManager.getToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    return headers;
  };

  const doFetch = (headers: Headers) =>
    fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      credentials: "include",
    });

  const response = await doFetch(buildHeaders());

  if (response.status === 401 && !isAuthRoute(path)) {
    const ok = await refreshSession();
    if (ok) {
      return doFetch(buildHeaders());
    }
    handleSessionExpired();
    // Don't return the 401 response — session is expired, redirect is in progress.
    // Throwing prevents caller from trying to read the 401 body as SSE.
    throw new DOMException("Session expired", "AbortError");
  }

  return response;
}

// 匯出 API client
export default apiClient;
