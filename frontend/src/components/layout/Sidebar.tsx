"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { useUser } from "@/hooks/useAuth";
import { usePermissions } from "@/hooks/usePermissions";
import {
  LayoutDashboard,
  Server,
  FolderTree,
  Key,
  ListTodo,
  History,
  Users,
  Shield,
  FileText,
  ChevronLeft,
  ChevronRight,
  FileCode,
  ScrollText,
  PlayCircle,
  Bot,
} from "lucide-react";
import { useSidebar } from "@/contexts/SidebarContext";

interface NavItem {
  title: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  requiredPermission?: string;
}

const navItems: NavItem[] = [
  {
    title: "Dashboard",
    href: "/dashboard",
    icon: LayoutDashboard,
  },
  {
    title: "Devices",
    href: "/devices",
    icon: Server,
  },
  {
    title: "Groups",
    href: "/groups",
    icon: FolderTree,
  },
  {
    title: "Credentials",
    href: "/credentials",
    icon: Key,
  },
  {
    title: "Scripts",
    href: "/scripts",
    icon: FileCode,
  },
  {
    title: "Tasks",
    href: "/tasks",
    icon: ListTodo,
  },
  {
    title: "Runs",
    href: "/executions/runs",
    icon: PlayCircle,
  },
  {
    title: "Device Executions",
    href: "/executions",
    icon: History,
  },
];

const aiNavItems: NavItem[] = [
  {
    title: "AI Assistant",
    href: "/ai",
    icon: Bot,
    requiredPermission: "ai:read",
  },
];

const logsNavItems: NavItem[] = [
  {
    title: "Audit Logs",
    href: "/audit-logs",
    icon: FileText,
  },
  {
    title: "System Logs",
    href: "/logs",
    icon: ScrollText,
  },
];

const adminNavItems: NavItem[] = [
  {
    title: "Users",
    href: "/users",
    icon: Users,
    requiredPermission: "user:read",
  },
  {
    title: "Roles",
    href: "/roles",
    icon: Shield,
    requiredPermission: "role:read",
  },
];

export function Sidebar() {
  const pathname = usePathname();
  const user = useUser();
  const { collapsed, toggleCollapsed } = useSidebar();
  const { can } = usePermissions();

  const filterNavItems = (items: NavItem[]): NavItem[] =>
    items.filter((item) => {
      if (!item.requiredPermission) return true;
      const [resource, action] = item.requiredPermission.split(":");
      return can(resource, action);
    });

  const visibleAdminItems = filterNavItems(adminNavItems);

  return (
    <aside
      className={cn(
        "fixed left-0 top-0 z-40 h-screen border-r bg-card transition-all duration-300",
        collapsed ? "w-16" : "w-64"
      )}
    >
      <div className="flex h-full flex-col">
        {/* Logo */}
        <div
          className={cn(
            "flex h-16 items-center border-b",
            collapsed ? "justify-center" : "justify-between px-4"
          )}
        >
          {collapsed ? (
            <Link
              href="/dashboard"
              className="flex items-center justify-center"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <span className="text-xl font-bold">N</span>
              </div>
            </Link>
          ) : (
            <>
              <Link href="/dashboard" className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                  <span className="text-lg font-bold">N</span>
                </div>
                <span className="text-xl font-bold">NetOrch</span>
              </Link>
              <button
                onClick={toggleCollapsed}
                className="rounded-lg p-1.5 hover:bg-accent transition-colors"
                aria-label="Collapse sidebar"
              >
                <ChevronLeft className="h-5 w-5" />
              </button>
            </>
          )}
        </div>

        {/* Expand button for collapsed state */}
        {collapsed && (
          <div className="flex justify-center py-2 border-b">
            <button
              onClick={toggleCollapsed}
              className="rounded-lg p-1.5 hover:bg-accent transition-colors"
              aria-label="Expand sidebar"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Navigation */}
        <nav
          className={cn(
            "flex-1 overflow-y-auto",
            collapsed ? "space-y-2 py-4" : "space-y-6 p-4"
          )}
        >
          {/* Main Menu */}
          <div className="space-y-1">
            {!collapsed && (
              <div className="mb-3 px-3">
                <p className="text-xs font-medium text-muted-foreground/70 tracking-wider">
                  Main Menu
                </p>
              </div>
            )}
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = pathname === item.href;

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center rounded-lg text-sm font-medium transition-colors",
                    collapsed ? "justify-center p-3 mx-2" : "gap-3 px-3 py-2",
                    isActive
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                  )}
                  title={collapsed ? item.title : undefined}
                >
                  <Icon className="h-5 w-5 flex-shrink-0" />
                  {!collapsed && <span>{item.title}</span>}
                </Link>
              );
            })}
          </div>

          {/* AI Tools */}
          <div className="space-y-1">
            {!collapsed && (
              <div className="mb-3 px-3 pt-2 border-t">
                <p className="text-xs font-medium text-muted-foreground/70 tracking-wider mt-2">
                  AI Tools
                </p>
              </div>
            )}
            {collapsed && <div className="border-t mx-2 my-2" />}
            {filterNavItems(aiNavItems).map((item) => {
              const Icon = item.icon;
              const isActive = pathname === item.href;

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center rounded-lg text-sm font-medium transition-colors",
                    collapsed ? "justify-center p-3 mx-2" : "gap-3 px-3 py-2",
                    isActive
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                  )}
                  title={collapsed ? item.title : undefined}
                >
                  <Icon className="h-5 w-5 flex-shrink-0" />
                  {!collapsed && <span>{item.title}</span>}
                </Link>
              );
            })}
          </div>

          {/* Logs */}
          <div className="space-y-1">
            {!collapsed && (
              <div className="mb-3 px-3 pt-2 border-t">
                <p className="text-xs font-medium text-muted-foreground/70 tracking-wider mt-2">
                  Logs
                </p>
              </div>
            )}
            {collapsed && <div className="border-t mx-2 my-2" />}
            {logsNavItems.map((item) => {
              const Icon = item.icon;
              const isActive = pathname === item.href;

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center rounded-lg text-sm font-medium transition-colors",
                    collapsed ? "justify-center p-3 mx-2" : "gap-3 px-3 py-2",
                    isActive
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                  )}
                  title={collapsed ? item.title : undefined}
                >
                  <Icon className="h-5 w-5 flex-shrink-0" />
                  {!collapsed && <span>{item.title}</span>}
                </Link>
              );
            })}
          </div>

          {/* Admin Menu */}
          {visibleAdminItems.length > 0 && (
            <div className="space-y-1">
              {!collapsed && (
                <div className="mb-3 px-3 pt-2 border-t">
                  <p className="text-xs font-medium text-muted-foreground/70 tracking-wider mt-2">
                    Administration
                  </p>
                </div>
              )}
              {collapsed && <div className="border-t mx-2 my-2" />}
              {visibleAdminItems.map((item) => {
                const Icon = item.icon;
                const isActive = pathname === item.href;

                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "flex items-center rounded-lg text-sm font-medium transition-colors",
                      collapsed ? "justify-center p-3 mx-2" : "gap-3 px-3 py-2",
                      isActive
                        ? "bg-primary text-primary-foreground"
                        : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                    )}
                    title={collapsed ? item.title : undefined}
                  >
                    <Icon className="h-5 w-5 flex-shrink-0" />
                    {!collapsed && <span>{item.title}</span>}
                  </Link>
                );
              })}
            </div>
          )}
        </nav>

        {/* Footer */}
        {!collapsed && (
          <div className="border-t p-4">
            {user && (
              <div className="text-xs text-muted-foreground">
                <p className="font-medium">{user.username}</p>
                <p className="truncate">{user.email}</p>
                {user?.is_superuser && (
                  <span className="mt-1 inline-block rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">
                    Admin
                  </span>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
