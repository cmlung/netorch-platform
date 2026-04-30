import { useState, useEffect, useCallback } from "react";
import { Search, FileCode } from "lucide-react";
import { useDebounce } from "use-debounce";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { scriptsApi } from "@/lib/api/scripts";
import { Script } from "@/types/script";

interface ScriptSelectorProps {
  onSelect: (script: Script) => void;
  selectedScriptId?: string;
  trigger?: React.ReactNode;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /** Filter scripts by type. If provided, only scripts of this type will be shown */
  scriptType?: 'python' | 'ansible' | 'ios_command';
}

export function ScriptSelector({
  onSelect,
  selectedScriptId,
  trigger,
  open: controlledOpen,
  onOpenChange,
  scriptType,
}: ScriptSelectorProps) {
  const [internalOpen, setInternalOpen] = useState(false);
  const isControlled = controlledOpen !== undefined;
  const open = isControlled ? controlledOpen : internalOpen;
  const setOpen = isControlled ? onOpenChange! : setInternalOpen;
  const [search, setSearch] = useState("");
  const [debouncedSearch] = useDebounce(search, 300);
  const [scripts, setScripts] = useState<Script[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  const fetchScripts = useCallback(async () => {
    try {
      setIsLoading(true);
      const response = await scriptsApi.list({
        search: debouncedSearch || undefined,
        script_type: scriptType || undefined,
        page_size: 50,
      });
      setScripts(response.data);
    } catch (error) {
      console.error("Failed to fetch scripts:", error);
    } finally {
      setIsLoading(false);
    }
  }, [debouncedSearch, scriptType]);

  useEffect(() => {
    if (open) {
      fetchScripts();
    }
  }, [open, fetchScripts]);

  const handleSelect = (script: Script) => {
    onSelect(script);
    setOpen(false);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {trigger || (
          <Button variant="outline">
            {selectedScriptId ? "Change Script" : "Select Script"}
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="max-w-2xl max-h-[80vh] flex flex-col">
        <DialogHeader>
          <DialogTitle>Select Script</DialogTitle>
        </DialogHeader>
        
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Search scripts..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9"
          />
        </div>

        <ScrollArea className="flex-1 mt-4 h-[400px]">
          {isLoading ? (
            <div className="p-4 text-center text-muted-foreground">Loading...</div>
          ) : scripts.length === 0 ? (
            <div className="p-4 text-center text-muted-foreground">
              No scripts found.
            </div>
          ) : (
            <div className="grid gap-2">
              {scripts.map((script) => (
                <div
                  key={script.id}
                  className={`flex items-center justify-between p-3 rounded-md border cursor-pointer hover:bg-accent transition-colors ${
                    script.id === selectedScriptId ? "border-primary bg-accent" : ""
                  }`}
                  onClick={() => handleSelect(script)}
                >
                  <div className="flex items-center gap-3">
                    <div className="flex h-9 w-9 items-center justify-center rounded-full bg-primary/10">
                      <FileCode className="h-4 w-4 text-primary" />
                    </div>
                    <div>
                      <div className="font-medium">{script.name}</div>
                      <div className="text-xs text-muted-foreground truncate max-w-[300px]">
                        {script.description || "No description"}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant="outline" className="capitalize">
                      {script.script_type}
                    </Badge>
                    {script.id === selectedScriptId && (
                      <Badge>Selected</Badge>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </ScrollArea>
      </DialogContent>
    </Dialog>
  );
}
