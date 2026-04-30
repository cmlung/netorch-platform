import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";
import {
  buildReturnToPath,
  isAuthRoute,
  isPublicRoute,
  normalizePathname,
} from "./lib/auth-routing";
import { SESSION_COOKIE_NAME } from "./lib/auth-session";

export function middleware(request: NextRequest) {
  const pathname = normalizePathname(request.nextUrl.pathname);

  // 只信任 server-issued session cookie（HttpOnly）
  const isAuthenticated = Boolean(request.cookies.get(SESSION_COOKIE_NAME)?.value);

  // 檢查是否為公開路由
  const publicRoute = isPublicRoute(pathname);
  const authRoute = isAuthRoute(pathname);

  // 如果是首頁且已登入，重導向到 dashboard
  if (pathname === "/" && isAuthenticated) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }

  // 如果是認證路由且已登入，重導向到 dashboard
  if (authRoute && isAuthenticated) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }

  // 如果不是公開路由且未登入，重導向到 login
  if (!publicRoute && !isAuthenticated) {
    // 儲存原始 URL 以便登入後重導向
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set(
      "from",
      buildReturnToPath(pathname, request.nextUrl.search)
    );
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

// 設定 middleware 匹配的路徑
export const config = {
  matcher: [
    /*
     * Match all request paths except for the ones starting with:
     * - api (API routes)
     * - _next/static (static files)
     * - _next/image (image optimization files)
     * - favicon.ico (favicon file)
     * - public files (images, etc.)
     */
    "/((?!api|_next/static|_next/image|favicon.ico|.*\\.png$|.*\\.jpg$|.*\\.jpeg$|.*\\.gif$|.*\\.svg$).*)",
  ],
};
