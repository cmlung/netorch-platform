import { useId } from "react";
import {
  ChevronsLeft,
  ChevronLeft,
  ChevronRight,
  ChevronsRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { PAGE_SIZE_OPTIONS } from "@/lib/pagination";

interface PaginationFooterProps {
  page: number;
  pageSize: number;
  total: number;
  totalPages: number;
  onPageChange: (page: number) => void;
  onPageSizeChange?: (pageSize: number) => void;
  pageSizeOptions?: readonly number[];
  noun?: string;
}

export function PaginationFooter({
  page,
  pageSize,
  total,
  totalPages,
  onPageChange,
  onPageSizeChange,
  pageSizeOptions = PAGE_SIZE_OPTIONS,
  noun = "entries",
}: PaginationFooterProps) {
  const labelId = useId();

  return (
    <nav aria-label="Pagination" className="flex items-center justify-between border-t border-border/40 pt-4">
      {/* Left: row summary */}
      <p className="text-sm text-muted-foreground tabular-nums">
        {total === 0 ? (
          `No ${noun}`
        ) : (
          <>
            Showing{" "}
            <span className="font-medium text-foreground">
              {(page - 1) * pageSize + 1}
            </span>
            {" - "}
            <span className="font-medium text-foreground">
              {Math.min(page * pageSize, total)}
            </span>
            {" of "}
            <span className="font-medium text-foreground">
              {total.toLocaleString()}
            </span>
            {" " + noun}
          </>
        )}
      </p>

      {/* Center: page size selector (optional) */}
      {onPageSizeChange && (
        <div className="flex items-center gap-2">
          <span id={labelId} className="text-sm text-muted-foreground whitespace-nowrap">
            Rows per page
          </span>
          <Select
            value={String(pageSize)}
            onValueChange={(v) => onPageSizeChange(Number(v))}
          >
            <SelectTrigger className="h-8 w-[76px] text-sm" aria-labelledby={labelId}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent align="center">
              {pageSizeOptions.map((size) => (
                <SelectItem key={size} value={String(size)}>
                  {size}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )}

      {/* Right: page navigation (hidden when empty) */}
      {total > 0 && (
        <div className="flex items-center gap-1.5">
          <span className="text-sm text-muted-foreground tabular-nums mr-2">
            Page{" "}
            <span className="font-medium text-foreground">{page}</span>
            {" / "}
            <span className="font-medium text-foreground">{totalPages}</span>
          </span>
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            onClick={() => onPageChange(1)}
            disabled={page <= 1}
            aria-label="First page"
          >
            <ChevronsLeft className="h-4 w-4" />
          </Button>
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            onClick={() => onPageChange(page - 1)}
            disabled={page <= 1}
            aria-label="Previous page"
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            onClick={() => onPageChange(page + 1)}
            disabled={page >= totalPages}
            aria-label="Next page"
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
          <Button
            variant="outline"
            size="icon"
            className="h-8 w-8"
            onClick={() => onPageChange(totalPages)}
            disabled={page >= totalPages}
            aria-label="Last page"
          >
            <ChevronsRight className="h-4 w-4" />
          </Button>
        </div>
      )}
    </nav>
  );
}
