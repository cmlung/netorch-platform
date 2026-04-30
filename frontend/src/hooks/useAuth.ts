import { create } from "zustand";
import { persist } from "zustand/middleware";
import apiClient, { tokenManager, handleApiError } from "@/lib/api";
import type {
  User,
  LoginRequest,
  LoginResponse,
  RegisterRequest,
  ChangePasswordRequest,
  ForgotPasswordRequest,
  ResetPasswordRequest,
} from "@/types/auth";

// Auth Store State
interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  hasHydrated: boolean;
  hasSessionChecked: boolean;

  // Actions
  login: (credentials: LoginRequest) => Promise<void>;
  logout: () => Promise<void>;
  register: (data: RegisterRequest) => Promise<void>;
  fetchCurrentUser: () => Promise<void>;
  updateProfile: (data: Partial<User>) => Promise<void>;
  changePassword: (data: ChangePasswordRequest) => Promise<void>;
  forgotPassword: (data: ForgotPasswordRequest) => Promise<void>;
  resetPassword: (data: ResetPasswordRequest) => Promise<void>;
  refreshToken: () => Promise<void>;
  clearError: () => void;
  setUser: (user: User | null) => void;
  setHydrated: (hydrated: boolean) => void;
  restoreFromStorage: () => void;
}

// 建立 Auth Store
export const useAuth = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      isAuthenticated: false,
      isLoading: false,
      error: null,
      hasHydrated: false,
      hasSessionChecked: false,

      // 登入
      login: async (credentials: LoginRequest) => {
        set({ isLoading: true, error: null });
        try {
          const response = await apiClient.post<LoginResponse>(
            "/auth/login",
            credentials
          );

          const { access_token, user } = response.data;
          tokenManager.setToken(access_token);

          set({
            user,
            isAuthenticated: true,
            isLoading: false,
            error: null,
            hasSessionChecked: true,
          });
        } catch (error) {
          const errorMessage = handleApiError(error);
          tokenManager.clearTokens();
          set({
            user: null,
            isAuthenticated: false,
            isLoading: false,
            error: errorMessage.message,
            hasSessionChecked: true,
          });
          throw error;
        }
      },

      // 登出
      logout: async () => {
        set({ isLoading: true, error: null });
        try {
          // 呼叫 logout API（cookie-based）
          await apiClient.post("/auth/logout");
        } catch (error) {
          // 即使 API 失敗也要清除本地狀態
          console.error("Logout API failed:", error);
        } finally {
          tokenManager.clearTokens();
          set({
            user: null,
            isAuthenticated: false,
            isLoading: false,
            error: null,
            hasSessionChecked: true,
          });
        }
      },

      // 註冊（註冊成功後自動登入）
      register: async (data: RegisterRequest) => {
        set({ isLoading: true, error: null });
        try {
          await apiClient.post<User>("/auth/register", data);
          await get().login({
            username: data.username,
            password: data.password,
          });
        } catch (error) {
          const errorMessage = handleApiError(error);
          set({
            isLoading: false,
            error: errorMessage.message,
            hasSessionChecked: true,
          });
          throw error;
        }
      },

      // 取得當前使用者資訊（以伺服器 session 為準）
      fetchCurrentUser: async () => {
        set({ isLoading: true, error: null });
        try {
          const response = await apiClient.get<User>("/auth/me");
          const user = response.data;

          set({
            user,
            isAuthenticated: true,
            isLoading: false,
            error: null,
            hasSessionChecked: true,
          });
        } catch (error) {
          tokenManager.clearTokens();
          const errorMessage = handleApiError(error);
          set({
            user: null,
            isAuthenticated: false,
            isLoading: false,
            error: errorMessage.message,
            hasSessionChecked: true,
          });
          throw error;
        }
      },

      // 更新個人資料
      updateProfile: async (data: Partial<User>) => {
        set({ isLoading: true, error: null });
        try {
          const response = await apiClient.put<User>("/auth/me", data);
          const user = response.data;

          set({
            user,
            isAuthenticated: true,
            isLoading: false,
            error: null,
          });
        } catch (error) {
          const errorMessage = handleApiError(error);
          set({
            isLoading: false,
            error: errorMessage.message,
          });
          throw error;
        }
      },

      // 修改密碼
      changePassword: async (data: ChangePasswordRequest) => {
        set({ isLoading: true, error: null });
        try {
          await apiClient.put("/auth/change-password", data);
          set({
            isLoading: false,
            error: null,
          });
        } catch (error) {
          const errorMessage = handleApiError(error);
          set({
            isLoading: false,
            error: errorMessage.message,
          });
          throw error;
        }
      },

      // 忘記密碼
      forgotPassword: async (data: ForgotPasswordRequest) => {
        set({ isLoading: true, error: null });
        try {
          await apiClient.post("/auth/forgot-password", data);
          set({
            isLoading: false,
            error: null,
          });
        } catch (error) {
          const errorMessage = handleApiError(error);
          set({
            isLoading: false,
            error: errorMessage.message,
          });
          throw error;
        }
      },

      // 重設密碼
      resetPassword: async (data: ResetPasswordRequest) => {
        set({ isLoading: true, error: null });
        try {
          await apiClient.post("/auth/reset-password", data);
          set({
            isLoading: false,
            error: null,
          });
        } catch (error) {
          const errorMessage = handleApiError(error);
          set({
            isLoading: false,
            error: errorMessage.message,
          });
          throw error;
        }
      },

      // Refresh token（cookie-based）
      refreshToken: async () => {
        try {
          const response = await apiClient.post<{ access_token: string }>(
            "/auth/refresh",
            {}
          );

          if (response.data?.access_token) {
            tokenManager.setToken(response.data.access_token);
          }

          await get().fetchCurrentUser();
        } catch (error) {
          tokenManager.clearTokens();
          set({
            user: null,
            isAuthenticated: false,
            hasSessionChecked: true,
            error: "Session expired, please login again",
          });
          throw error;
        }
      },

      // 清除錯誤
      clearError: () => {
        set({ error: null });
      },

      // 設定使用者（用於外部更新）
      setUser: (user: User | null) => {
        set({
          user,
          isAuthenticated: !!user,
          hasSessionChecked: true,
        });
      },

      setHydrated: (hydrated: boolean) => {
        set({ hasHydrated: hydrated });
      },

      restoreFromStorage: () => {
        const user = get().user;
        set({
          // 僅作為 UI 初始狀態，實際授權仍由 fetchCurrentUser 驗證
          isAuthenticated: !!user,
          hasSessionChecked: false,
        });
      },
    }),
    {
      name: "auth-storage",
      // 只持久化 user，避免前端持久化授權真實性
      partialize: (state) => ({
        user: state.user,
      }),
      onRehydrateStorage: () => (state) => {
        state?.setHydrated(true);
        state?.restoreFromStorage();
      },
    }
  )
);

// Helper hooks
export const useUser = () => useAuth((state) => state.user);
export const useIsAuthenticated = () =>
  useAuth((state) => state.isAuthenticated);
export const useAuthLoading = () => useAuth((state) => state.isLoading);
export const useAuthError = () => useAuth((state) => state.error);
