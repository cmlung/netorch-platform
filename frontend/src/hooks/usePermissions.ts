import { useAuth } from "@/hooks/useAuth";

/**
 * Hook for checking user permissions.
 *
 * Reads the flat permission strings from the Zustand auth store
 * and provides a `can(resource, action)` predicate for UI gating.
 *
 * Superusers receive ["*"] from the backend; `can()` treats this
 * as a wildcard that grants all permissions.
 */
export function usePermissions() {
  const user = useAuth((state) => state.user);
  const permissions = user?.permissions ?? [];

  const can = (resource: string, action: string): boolean => {
    if (!user) return false;
    if (permissions.includes("*")) return true;
    return permissions.includes(`${resource}:${action}`);
  };

  return { permissions, can };
}
