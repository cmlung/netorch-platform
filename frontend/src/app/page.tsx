"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";
import { ThemeToggle } from "@/components/theme-toggle";
import Link from "next/link";

export default function Home() {
  const router = useRouter();
  const { isAuthenticated } = useAuth();
  const [isChecking, setIsChecking] = useState(true);

  useEffect(() => {
    // 如果已登入，重導向到 dashboard
    if (isAuthenticated) {
      router.push("/dashboard");
    } else {
      // 未登入，顯示首頁
      setIsChecking(false);
    }
  }, [isAuthenticated, router]);

  // 在檢查登入狀態時，顯示 loading 或空白頁面，避免閃現
  if (isChecking) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center">
        <div className="fixed top-4 right-4 z-50">
          <ThemeToggle />
        </div>
        {/* 可選：顯示 loading spinner */}
        <div className="text-center">
          <div className="inline-block h-8 w-8 animate-spin rounded-full border-4 border-solid border-current border-r-transparent align-[-0.125em] motion-reduce:animate-[spin_1.5s_linear_infinite]"></div>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-8 md:p-24">
      {/* Theme Toggle - 右上角 */}
      <div className="fixed top-4 right-4 z-50">
        <ThemeToggle />
      </div>

      <div className="z-10 max-w-5xl w-full items-center justify-center">
        {/* Header */}
        <div className="text-center mb-12">
          <h1 className="text-5xl md:text-6xl font-bold mb-4 bg-gradient-to-r from-blue-600 to-purple-600 dark:from-blue-400 dark:to-purple-400 bg-clip-text text-transparent">
            NetOrch
          </h1>
          <p className="text-xl text-muted-foreground mb-2">
            Network Orchestration Platform
          </p>
          <p className="text-sm text-muted-foreground">
            Network Automation and Orchestration Platform
          </p>
        </div>

        {/* Status Badge */}
        <div className="flex justify-center mb-8">
          <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 text-sm font-medium">
            <span className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></span>
            System Online
          </div>
        </div>

        {/* Feature Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-12">
          <div className="p-6 border rounded-lg bg-card hover:shadow-lg transition-shadow">
            <div className="text-3xl mb-3">🖥️</div>
            <h2 className="text-xl font-semibold mb-2">Device Management</h2>
            <p className="text-sm text-muted-foreground">
              Manage network devices, credentials, and API keys
            </p>
          </div>
          <div className="p-6 border rounded-lg bg-card hover:shadow-lg transition-shadow">
            <div className="text-3xl mb-3">⚡</div>
            <h2 className="text-xl font-semibold mb-2">Automation Tasks</h2>
            <p className="text-sm text-muted-foreground">
              Execute Ansible playbooks and Python scripts
            </p>
          </div>
          <div className="p-6 border rounded-lg bg-card hover:shadow-lg transition-shadow">
            <div className="text-3xl mb-3">📊</div>
            <h2 className="text-xl font-semibold mb-2">Execution History</h2>
            <p className="text-sm text-muted-foreground">
              Track task execution status and results
            </p>
          </div>
        </div>

        {/* Quick Links */}
        <div className="flex flex-col sm:flex-row gap-4 justify-center items-center">
          <Link
            href="/login"
            className="px-6 py-3 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors font-medium"
          >
            Login
          </Link>
          <Link
            href="/register"
            className="px-6 py-3 border border-border rounded-lg hover:bg-accent transition-colors font-medium"
          >
            Register
          </Link>
          <a
            href="http://localhost:8000/docs"
            target="_blank"
            rel="noopener noreferrer"
            className="px-6 py-3 border border-border rounded-lg hover:bg-accent transition-colors font-medium"
          >
            API Documentation
          </a>
        </div>
      </div>
    </main>
  );
}
