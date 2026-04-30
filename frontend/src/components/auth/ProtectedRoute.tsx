"use client";

import { useEffect } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { usePermissions } from "@/hooks/usePermissions";
import { buildReturnToPath } from "@/lib/auth-routing";
import { toast } from "sonner";

interface ProtectedRouteProps {
  children: React.ReactNode;
  requireAuth?: boolean;
  /** @deprecated Use requiredPermission instead for fine-grained RBAC gating */
  requireAdmin?: boolean;
  /** Permission string in "resource:action" format (e.g., "device:read") */
  requiredPermission?: string;
  redirectTo?: string;
}

export function ProtectedRoute({
  children,
  requireAuth = true,
  requireAdmin = false,
  requiredPermission,
  redirectTo = "/login",
}: ProtectedRouteProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const {
    hasHydrated,
    hasSessionChecked,
    isAuthenticated,
    user,
    fetchCurrentUser,
  } = useAuth();
  const { can } = usePermissions();

  const currentSearch = searchParams.toString();
  const returnTo = buildReturnToPath(
    pathname,
    currentSearch ? `?${currentSearch}` : ""
  );
  const redirectWithFrom = `${redirectTo}?from=${encodeURIComponent(returnTo)}`;

  // Check permission once for use in both useEffect and render guard
  const hasRequiredPermission = (() => {
    if (!requiredPermission) return true;
    const [resource, action] = requiredPermission.split(":");
    if (resource && action) return can(resource, action);
    return true;
  })();

  useEffect(() => {
    if (!hasHydrated) {
      return;
    }

    // 先以伺服器 session 驗證，避免信任前端持久化狀態
    if (requireAuth && !hasSessionChecked) {
      fetchCurrentUser().catch(() => {
        router.replace(redirectWithFrom);
      });
      return;
    }

    // 如果需要認證但未登入
    if (requireAuth && !isAuthenticated) {
      router.replace(redirectWithFrom);
      return;
    }

    // 如果已登入但沒有 user 資料，嘗試取得
    if (requireAuth && isAuthenticated && !user) {
      fetchCurrentUser().catch(() => {
        router.replace(redirectWithFrom);
      });
      return;
    }

    // 如果需要 admin 權限但不是 admin
    if (requireAdmin && user && !user.is_superuser) {
      router.replace("/dashboard");
      return;
    }

    // Permission-based gating (per D-12)
    if (requiredPermission && user && !hasRequiredPermission) {
      toast.error("You do not have permission to access this page");
      router.replace("/dashboard");
      return;
    }
  }, [
    hasHydrated,
    hasSessionChecked,
    requireAuth,
    requireAdmin,
    requiredPermission,
    hasRequiredPermission,
    isAuthenticated,
    user,
    router,
    fetchCurrentUser,
    redirectWithFrom,
  ]);

  // 如果需要認證但未登入，顯示載入中
  if (
    requireAuth &&
    (!hasHydrated || !hasSessionChecked || !isAuthenticated || !user)
  ) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary mx-auto mb-4"></div>
          <p className="text-muted-foreground">載入中...</p>
        </div>
      </div>
    );
  }

  // 如果需要 admin 但不是 admin，顯示載入中（等待重導向）
  if (requireAdmin && user && !user.is_superuser) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary mx-auto mb-4"></div>
          <p className="text-muted-foreground">重導向中...</p>
        </div>
      </div>
    );
  }

  // 如果缺少必要權限，顯示重導向中（等待重導向）
  if (requiredPermission && user && !hasRequiredPermission) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary mx-auto mb-4"></div>
          <p className="text-muted-foreground">重導向中...</p>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
