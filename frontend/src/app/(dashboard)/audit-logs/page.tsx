"use client";

import { useUser } from "@/hooks/useAuth";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { AuditLogTable } from "@/components/audit-logs/AuditLogTable";

export default function AuditLogsPage() {
  const user = useUser();
  const router = useRouter();

  // 檢查是否為 admin
  useEffect(() => {
    if (user && !user.is_superuser) {
      router.push("/dashboard");
    }
  }, [user, router]);

  if (!user?.is_superuser) {
    return null;
  }

  return (
    <div className="container py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Audit Logs</h1>
        <p className="text-muted-foreground mt-2">
          View system operation records
        </p>
      </div>
      <AuditLogTable />
    </div>
  );
}
