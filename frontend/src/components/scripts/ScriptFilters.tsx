import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Search, Trash2, Loader2 } from "lucide-react";
import { usePermissions } from "@/hooks/usePermissions";

interface ScriptFiltersProps {
  search: string;
  onSearchChange: (value: string) => void;
  type: string;
  onTypeChange: (value: string) => void;
  selectedCount?: number;
  onBulkDelete?: () => void;
  isDeleting?: boolean;
}

export function ScriptFilters({
  search,
  onSearchChange,
  type,
  onTypeChange,
  selectedCount = 0,
  onBulkDelete,
  isDeleting = false,
}: ScriptFiltersProps) {
  const { can } = usePermissions();
  return (
    <div className="flex items-center gap-2">
      <div className="relative w-64">
        <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search scripts..."
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          className="pl-8"
        />
      </div>
      <Select value={type} onValueChange={onTypeChange}>
        <SelectTrigger className="w-[180px]">
          <SelectValue placeholder="Script Type" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="all">All Types</SelectItem>
          <SelectItem value="python">Python</SelectItem>
          <SelectItem value="ansible">Ansible</SelectItem>
          <SelectItem value="ios_command">IOS Command</SelectItem>
        </SelectContent>
      </Select>
      {can("script", "delete") && selectedCount > 0 && onBulkDelete && (
        <Button
          variant="destructive"
          size="sm"
          onClick={onBulkDelete}
          disabled={isDeleting}
        >
          {isDeleting ? (
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
          ) : (
            <Trash2 className="mr-2 h-4 w-4" />
          )}
          Delete Selected ({selectedCount})
        </Button>
      )}
    </div>
  );
}
