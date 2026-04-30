"use client";

import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { useUser } from "@/hooks/useAuth";
import { useRouter, useSearchParams } from "next/navigation";
import { LogsFiltersComponent } from "@/components/logs/logs-filters";
import { LogEntry } from "@/components/logs/log-entry";
import { ShieldAlert } from "lucide-react";
import {
  Table,
  TableBody,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { LogsFilters, LogEntry as LogEntryType } from "@/types/log";
import { logsApi } from "@/lib/api/logs";
import { showErrorToast } from "@/lib/toast-utils";
import { TraceTimeline } from "@/components/logs/trace-timeline";
import { LogDetailsSheet } from "@/components/logs/log-details-sheet";
import { useDebounce } from "use-debounce";

export default function LogsPage() {
  const user = useUser();
  const router = useRouter();
  const searchParams = useSearchParams();
  
  // Initialize filters from URL params
  const [filters, setFilters] = useState<LogsFilters>({
    limit: 100,
    request_id: searchParams.get("request_id") || undefined,
    correlation_id: searchParams.get("correlation_id") || undefined,
    task_id: searchParams.get("task_id") || undefined,
    execution_id: searchParams.get("execution_id") || undefined,
    search: searchParams.get("search") || undefined,
  });
  
  // Debounce search term to prevent rapid API calls
  const [debouncedSearch] = useDebounce(filters.search, 500);
  
  // Create query filters that use the debounced search
  const queryFilters = {
    ...filters,
    search: debouncedSearch,
  };

  const [selectedLog, setSelectedLog] = useState<LogEntryType | null>(null);
  const [isSheetOpen, setIsSheetOpen] = useState(false);

  const handleLogClick = (log: LogEntryType) => {
    setSelectedLog(log);
    setIsSheetOpen(true);
  };

  // Update filters when URL params change
  useEffect(() => {
    setFilters(prev => ({
      ...prev,
      request_id: searchParams.get("request_id") || undefined,
      correlation_id: searchParams.get("correlation_id") || undefined,
      task_id: searchParams.get("task_id") || undefined,
      execution_id: searchParams.get("execution_id") || undefined,
    }));
  }, [searchParams]);

  // Redirect non-admin users
  useEffect(() => {
    if (user && !user.is_superuser) {
      router.push("/dashboard");
    }
  }, [user, router]);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["logs", queryFilters],
    queryFn: () => logsApi.getLogs(queryFilters),
    enabled: !!user?.is_superuser,
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  // Handle error with toast
  if (error) {
    showErrorToast(error, "Failed to fetch logs");
  }

  if (!user?.is_superuser) {
    return (
      <div className="container py-8">
        <div className="flex flex-col items-center justify-center h-[400px] space-y-4">
          <ShieldAlert className="h-12 w-12 text-destructive" />
          <h2 className="text-xl font-semibold">Access Denied</h2>
          <p className="text-muted-foreground">
            You do not have permission to view audit logs.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="container py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">System Logs</h1>
        <p className="text-muted-foreground mt-2">
          View and search system logs
        </p>
      </div>

      <div className="space-y-4">
        <LogsFiltersComponent
          filters={filters}
          onFiltersChange={setFilters}
          onRefresh={() => refetch()}
          isRefreshing={isLoading}
        />

        {/* Trace Timeline View */}
        {/* Show timeline if we have a search term that looks like a UUID (potential correlation ID) */}
        {(filters.correlation_id || (filters.search && /^[0-9a-fA-F-]{36}$/.test(filters.search))) && data?.data?.items && (
          <TraceTimeline logs={data.data.items} />
        )}

        <div className="rounded-md border">
          {isLoading ? (
            <div className="flex items-center justify-center h-64">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
            </div>
          ) : data?.data?.items && data.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-[180px]">Timestamp</TableHead>
                  <TableHead className="w-[100px]">Level</TableHead>
                  <TableHead className="max-w-[400px]">Message</TableHead>
                  <TableHead>User</TableHead>
                  <TableHead>Device</TableHead>
                  <TableHead>Task</TableHead>
                  <TableHead className="w-[50px]"></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.data.items.map((log, index) => {
                  const rowId = `${log.timestamp}-${index}`;
                  return (
                    <LogEntry 
                      key={rowId} 
                      log={log}
                      onClick={handleLogClick}
                    />
                  );
                })}
              </TableBody>
            </Table>
          ) : (
            <div className="flex flex-col items-center justify-center h-64 text-muted-foreground">
              <p>No logs found</p>
            </div>
          )}
        </div>
      </div>

      <LogDetailsSheet 
        log={selectedLog}
        isOpen={isSheetOpen}
        onClose={() => setIsSheetOpen(false)}
      />
    </div>
  );
}
