"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { auditLogApi } from "@/lib/api/audit-logs";
import { AuditLog, AuditLogFilters } from "@/types/audit-log";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { format } from "date-fns";
import {
  Loader2,
  Download,
  Search,
  Box,
  FileCode,
  Play,
  User,
  Server,
  Key,
  Shield,
  Info,
} from "lucide-react";
import { AuditLogDetailsSheet } from "./AuditLogDetailsSheet";
import { Badge } from "@/components/ui/badge";
import { DateRange } from "react-day-picker";
import { DatePickerWithRange } from "@/components/ui/date-range-picker";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { PaginationFooter } from "@/components/ui/pagination-footer";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";

const STORAGE_KEY = "netorch-audit-logs-page-size";

interface AuditLogTableProps {
  resourceType?: string;
  resourceId?: string;
  userId?: string;
  showFilters?: boolean;
}

export function AuditLogTable({
  resourceType,
  resourceId,
  userId,
  showFilters = true,
}: AuditLogTableProps) {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(() => getStoredPageSize(STORAGE_KEY));
  const [actionFilter, setActionFilter] = useState<string>("");
  const [search, setSearch] = useState<string>("");
  const [dateRange, setDateRange] = useState<DateRange | undefined>();
  const [selectedLog, setSelectedLog] = useState<AuditLog | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);

  // Construct filters
  const filters: AuditLogFilters = {
    page,
    page_size: pageSize,
    resource: resourceType,
    resource_id: resourceId,
    user_id: userId,
    action: actionFilter || undefined,
    search: search || undefined,
    start_date: dateRange?.from ? dateRange.from.toISOString() : undefined,
    end_date: dateRange?.to ? dateRange.to.toISOString() : undefined,
  };

  const { data, isLoading, isError } = useQuery({
    queryKey: ["audit-logs", filters],
    queryFn: () => auditLogApi.getLogs(filters),
    staleTime: 0, // Always consider data stale to force refetch on mount/focus
    refetchOnMount: true,
    refetchInterval: 5000, // Auto-refresh every 5 seconds
    refetchOnWindowFocus: true,
  });

  const handleRowClick = (log: AuditLog) => {
    setSelectedLog(log);
    setDetailsOpen(true);
  };

  const handleExport = async (format: "csv" | "json") => {
    try {
      const blob = await auditLogApi.exportLogs(format, filters);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `audit_logs_${new Date().toISOString()}.${format}`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      console.error("Export failed", error);
    }
  };

  const handleSearch = (value: string) => {
    setSearch(value);
    setPage(1);
  };

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setPageSize(newSize);
    setPage(1);
  };

  usePageOverflowCorrection(page, data?.total_pages, setPage);

  const getResourceIcon = (type: string) => {
    switch (type.toLowerCase()) {
      case "group":
        return <Box className="h-4 w-4 text-blue-500" />;
      case "device":
        return <Server className="h-4 w-4 text-green-500" />;
      case "script":
        return <FileCode className="h-4 w-4 text-purple-500" />;
      case "task":
        return <Play className="h-4 w-4 text-orange-500" />;
      case "user":
        return <User className="h-4 w-4 text-yellow-500" />;
      case "role":
        return <Shield className="h-4 w-4 text-red-500" />;
      case "credential":
      case "apikey":
        return <Key className="h-4 w-4 text-slate-500" />;
      default:
        return <Box className="h-4 w-4 text-muted-foreground" />;
    }
  };

  const getActionBadgeVariant = (action: string) => {
    switch (action.toLowerCase()) {
      case "create":
        return "default"; // Primary color (usually black/white)
      case "update":
        return "secondary"; // Secondary color (usually gray)
      case "delete":
        return "destructive"; // Red
      case "execute":
        return "outline"; // Outline
      case "security_violation":
        return "default"; // Will be overridden by className
      default:
        return "outline";
    }
  };

  const getActionBadgeClassName = (action: string) => {
    switch (action.toLowerCase()) {
      case "security_violation":
        // Distinct Amber/Orange style for Security Violation
        return "bg-amber-600 hover:bg-amber-700 text-white border-transparent";
      default:
        return "";
    }
  };

  return (
    <TooltipProvider delayDuration={0}>
      <div className="space-y-4">
        {showFilters && (
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="relative w-64">
                <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder="Search logs..."
                  className="pl-8"
                  value={search}
                  onChange={(e) => handleSearch(e.target.value)}
                />
              </div>

              <Select
                value={actionFilter}
                onValueChange={(value) => {
                  setActionFilter(value === "all" ? "" : value);
                  setPage(1);
                }}
              >
                <SelectTrigger className="w-[180px]">
                  <SelectValue placeholder="Filter by Action" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Actions</SelectItem>
                  <SelectItem value="login">Login</SelectItem>
                  <SelectItem value="logout">Logout</SelectItem>
                  <SelectItem value="create">Create</SelectItem>
                  <SelectItem value="update">Update</SelectItem>
                  <SelectItem value="delete">Delete</SelectItem>
                  <SelectItem value="execute">Execute</SelectItem>
                </SelectContent>
              </Select>

              <DatePickerWithRange
                date={dateRange}
                onDateChange={(range) => {
                  setDateRange(range);
                  setPage(1);
                }}
              />
            </div>

            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => handleExport("csv")}
              >
                <Download className="mr-2 h-4 w-4" />
                Export CSV
              </Button>
            </div>
          </div>
        )}

        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-[180px]">Timestamp</TableHead>
                <TableHead className="w-[200px]">User</TableHead>
                <TableHead className="w-[100px]">Action</TableHead>
                <TableHead>Resource</TableHead>
                <TableHead className="w-[140px] text-right">
                  IP Address
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading ? (
                <TableRow>
                  <TableCell colSpan={5} className="h-24 text-center">
                    <Loader2 className="mr-2 h-4 w-4 animate-spin inline" />
                    Loading...
                  </TableCell>
                </TableRow>
              ) : isError ? (
                <TableRow>
                  <TableCell
                    colSpan={5}
                    className="h-24 text-center text-red-500"
                  >
                    Error loading logs
                  </TableCell>
                </TableRow>
              ) : data?.logs.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={5} className="h-24 text-center">
                    No logs found
                  </TableCell>
                </TableRow>
              ) : (
                data?.logs.map((log) => {
                  const getResourceName = (details: any) => {
                    if (!details) return null;
                    
                    // Helper to extract name from an object
                    const extract = (obj: any) =>
                      obj?.name ||
                      obj?.hostname ||
                      obj?.username ||
                      obj?.key_name;

                    // 1. Check for explicit task_name/device_name (e.g. Security Violation)
                    if (details.task_name) return details.task_name;
                    if (details.device_name) return details.device_name;

                    // 2. Check for batch operations
                    if (log.action === "batch_delete" && details.count) {
                      return `Batch: ${details.count} Executions`;
                    }

                    // 3. Try direct properties first (create/delete)
                    const directName = extract(details);
                    if (directName) return directName;

                    // 4. Try nested properties (update)
                    if (details.new) return extract(details.new);
                    if (details.old) return extract(details.old);

                    return null;
                  };

                  const resourceName = getResourceName(log.details);

                  return (
                    <TableRow
                      key={log.id}
                      className="cursor-pointer hover:bg-muted/50"
                      onClick={() => handleRowClick(log)}
                    >
                      <TableCell className="whitespace-nowrap text-muted-foreground">
                        {format(new Date(log.timestamp), "yyyy-MM-dd HH:mm:ss")}
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <Avatar className="h-6 w-6">
                            <AvatarFallback className="text-xs">
                              {(log.username || "S")
                                .substring(0, 2)
                                .toUpperCase()}
                            </AvatarFallback>
                          </Avatar>
                          <span className="font-medium text-sm">
                            {log.username || "System"}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge 
                          variant={getActionBadgeVariant(log.action)}
                          className={getActionBadgeClassName(log.action)}
                        >
                          {log.action}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-3">
                          <div className="p-2 bg-muted rounded-md">
                            {getResourceIcon(log.resource)}
                          </div>
                          <div className="flex flex-col">
                            <span className="font-medium text-sm">
                              {resourceName || log.resource}
                            </span>
                            <div className="flex items-center gap-1 text-xs text-muted-foreground">
                              <span className="capitalize">{log.resource}</span>
                              {log.resource_id && (
                                <Tooltip>
                                  <TooltipTrigger asChild>
                                    <div
                                      className="flex items-center gap-1 ml-1 cursor-help hover:text-foreground transition-colors"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        navigator.clipboard.writeText(
                                          log.resource_id || ""
                                        );
                                      }}
                                    >
                                      <Info className="h-3 w-3" />
                                      <span className="sr-only">
                                        ID: {log.resource_id}
                                      </span>
                                    </div>
                                  </TooltipTrigger>
                                  <TooltipContent>
                                    <p className="font-mono text-xs">
                                      ID: {log.resource_id}
                                    </p>
                                    <p className="text-[10px] text-muted-foreground">
                                      Click to copy
                                    </p>
                                  </TooltipContent>
                                </Tooltip>
                              )}
                            </div>
                          </div>
                        </div>
                      </TableCell>
                      <TableCell className="text-muted-foreground text-sm font-mono">
                        {log.ip_address}
                      </TableCell>
                    </TableRow>
                  );
                })
              )}
            </TableBody>
          </Table>
        </div>

        {/* Pagination */}
        {data && (
          <PaginationFooter
            page={data.page}
            pageSize={pageSize}
            total={data.total}
            totalPages={data.total_pages}
            onPageChange={setPage}
            onPageSizeChange={handlePageSizeChange}
            noun="logs"
          />
        )}

        <AuditLogDetailsSheet
          log={selectedLog}
          open={detailsOpen}
          onOpenChange={setDetailsOpen}
        />
      </div>
    </TooltipProvider>
  );
}
