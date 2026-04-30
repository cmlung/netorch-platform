import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Search, RotateCw, X } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { LogsFilters } from "@/types/log";

interface LogsFiltersProps {
  filters: LogsFilters;
  onFiltersChange: (filters: LogsFilters) => void;
  onRefresh: () => void;
  isRefreshing: boolean;
}

export function LogsFiltersComponent({ 
  filters, 
  onFiltersChange,
  onRefresh,
  isRefreshing 
}: LogsFiltersProps) {
  const hasActiveFilters = filters.search || filters.level || filters.correlation_id;

  const clearFilters = () => {
    onFiltersChange({
      ...filters,
      request_id: undefined,
      correlation_id: undefined,
      task_id: undefined,
      execution_id: undefined,
      search: undefined,
    });
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        {/* Unified Search */}
        <div className="relative flex-1 min-w-[300px]">
          <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Search logs (Message, Request ID, Task ID, etc.)..."
            className="pl-8 text-sm"
            value={filters.search || ""}
            onChange={(e) =>
              onFiltersChange({
                ...filters,
                search: e.target.value || undefined,
              })
            }
            aria-label="Search Logs"
          />
        </div>

        {/* Log Level Filter */}
        <Select
          value={filters.level || "all"}
          onValueChange={(value) =>
            onFiltersChange({
              ...filters,
              level: value === "all" ? undefined : value,
            })
          }
        >
          <SelectTrigger className="w-[130px]" aria-label="Log Level">
            <SelectValue placeholder="All Levels" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Levels</SelectItem>
            <SelectItem value="error">ERROR</SelectItem>
            <SelectItem value="warning">WARNING</SelectItem>
            <SelectItem value="info">INFO</SelectItem>
            <SelectItem value="debug">DEBUG</SelectItem>
          </SelectContent>
        </Select>

        {/* Limit Filter */}
        <Select
          value={String(filters.limit || 100)}
          onValueChange={(value) =>
            onFiltersChange({ ...filters, limit: Number(value) })
          }
        >
          <SelectTrigger className="w-[90px]" aria-label="顯示數量">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="50">50</SelectItem>
            <SelectItem value="100">100</SelectItem>
            <SelectItem value="200">200</SelectItem>
            <SelectItem value="500">500</SelectItem>
          </SelectContent>
        </Select>

        {/* Clear Filters Button */}
        {hasActiveFilters && (
          <Button
            variant="ghost"
            size="sm"
            onClick={clearFilters}
            className="text-muted-foreground"
          >
            <X className="mr-1 h-4 w-4" />
            Clear
          </Button>
        )}

        {/* Refresh Button */}
        <Button
          variant="outline"
          size="sm"
          onClick={onRefresh}
          disabled={isRefreshing}
        >
          <RotateCw className={`mr-2 h-4 w-4 ${isRefreshing ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>
    </div>
  );
}
