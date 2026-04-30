const PUBLIC_ROUTES = new Set([
  "/",
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/editor-test",
]);

const AUTH_ROUTES = new Set([
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
]);

export const normalizePathname = (pathname: string): string => {
  if (!pathname) return "/";
  if (pathname !== "/" && pathname.endsWith("/")) {
    return pathname.replace(/\/+$/, "");
  }
  return pathname;
};

export const isPublicRoute = (pathname: string): boolean => {
  return PUBLIC_ROUTES.has(normalizePathname(pathname));
};

export const isAuthRoute = (pathname: string): boolean => {
  return AUTH_ROUTES.has(normalizePathname(pathname));
};

export const buildReturnToPath = (pathname: string, search = ""): string => {
  const normalizedPath = normalizePathname(pathname);
  if (!search) return normalizedPath;
  return `${normalizedPath}${search.startsWith("?") ? search : `?${search}`}`;
};

const isSafeInternalPath = (path: string): boolean => {
  if (!path.startsWith("/") || path.startsWith("//")) {
    return false;
  }

  try {
    const parsed = new URL(path, "http://localhost");
    return parsed.origin === "http://localhost";
  } catch {
    return false;
  }
};

export const resolvePostLoginRedirect = (
  from: string | null | undefined,
  fallback = "/dashboard"
): string => {
  if (!from || !isSafeInternalPath(from)) {
    return fallback;
  }

  const parsed = new URL(from, "http://localhost");
  const normalizedPath = normalizePathname(parsed.pathname);

  // 避免登入後再跳回 auth 頁造成 UX 迴圈
  if (isAuthRoute(normalizedPath)) {
    return fallback;
  }

  return `${normalizedPath}${parsed.search}${parsed.hash}`;
};
