import React, { useState, useMemo } from 'react';
import { format } from 'date-fns';
import { History, RotateCcw, FileCode } from 'lucide-react';
import { diffLines } from 'diff';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Badge } from '@/components/ui/badge';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { cn } from '@/lib/utils';

interface VersionBase {
  id: string;
  version_number: number;
  created_at: string;
  created_by?: string;
  creator?: {
    username: string;
    email: string;
  };
  change_message?: string;
  content?: string; // Optional, might not be loaded in list view
}

interface VersionHistoryDialogProps<T extends VersionBase> {
  versions: T[];
  currentVersion?: number;
  onRollback: (version: T) => Promise<void>;
  isLoading?: boolean;
  title?: string;
  // Controlled mode props
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  // Whether to show trigger button (default: true for uncontrolled mode)
  showTrigger?: boolean;
}

export function VersionHistoryDialog<T extends VersionBase>({
  versions,
  currentVersion,
  onRollback,
  isLoading = false,
  title = "Version History",
  open,
  onOpenChange,
  showTrigger = true,
}: VersionHistoryDialogProps<T>) {
  const [selectedVersion, setSelectedVersion] = useState<T | null>(null);
  const [isRollbackDialogOpen, setIsRollbackDialogOpen] = useState(false);

  // Internal state for uncontrolled mode
  const [internalOpen, setInternalOpen] = useState(false);

  // Use controlled mode if open prop is provided
  const isControlled = open !== undefined;
  const dialogOpen = isControlled ? open : internalOpen;
  const setDialogOpen = isControlled ? onOpenChange! : setInternalOpen;

  const handleRollback = async () => {
    if (selectedVersion) {
      await onRollback(selectedVersion);
      setIsRollbackDialogOpen(false);
      setSelectedVersion(null);
    }
  };

  // Compute diff when selected version changes
  const diffChanges = useMemo(() => {
    if (!selectedVersion) return null;

    // Find previous version (assuming versions might not be sorted, find by number)
    const previousVersion = versions.find(v => v.version_number === selectedVersion.version_number - 1);
    
    // If no previous version (v1), just show content as added or plain
    const oldText = previousVersion?.content || "";
    const newText = selectedVersion.content || "";

    if (!oldText && !newText) return [];

    return diffLines(oldText, newText);
  }, [selectedVersion, versions]);

  return (
    <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
      {showTrigger && (
        <DialogTrigger asChild>
          <Button variant="outline" size="sm">
            <History className="mr-2 h-4 w-4" />
            History
          </Button>
        </DialogTrigger>
      )}
      <DialogContent className="max-w-5xl h-[85vh] flex flex-col">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>
            View changes and rollback to previous versions. Green indicates additions, red indicates deletions.
          </DialogDescription>
        </DialogHeader>

        <div className="flex flex-1 gap-4 min-h-0 overflow-hidden">
          {/* Version List */}
          <div className="w-1/3 border-r pr-4 flex flex-col min-h-0">
            <ScrollArea className="h-full">
              <div className="space-y-2 pr-4">
                {versions.map((version) => (
                  <div
                    key={version.id}
                    className={cn(
                      "p-3 rounded-lg border cursor-pointer transition-colors hover:bg-muted/50",
                      selectedVersion?.id === version.id ? "bg-muted border-primary" : "bg-card",
                      currentVersion === version.version_number && "border-l-4 border-l-primary"
                    )}
                    onClick={() => setSelectedVersion(version)}
                  >
                    <div className="flex justify-between items-start mb-1">
                      <Badge variant="outline">v{version.version_number}</Badge>
                      <span className="text-xs text-muted-foreground">
                        {format(new Date(version.created_at), 'MMM d, HH:mm')}
                      </span>
                    </div>
                    <div className="text-sm font-medium truncate">
                      {version.change_message || "No description"}
                    </div>
                    <div className="text-xs text-muted-foreground mt-1">
                      by {version.creator?.username || "Unknown"}
                    </div>
                  </div>
                ))}
              </div>
            </ScrollArea>
          </div>

          {/* Version Details & Preview */}
          <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
            {selectedVersion ? (
              <>
                <div className="flex justify-between items-center mb-4 shrink-0">
                  <div>
                    <h3 className="text-lg font-semibold">
                      Version {selectedVersion.version_number}
                    </h3>
                    <p className="text-sm text-muted-foreground">
                      {format(new Date(selectedVersion.created_at), 'PPP pp')}
                    </p>
                  </div>
                  
                  <AlertDialog open={isRollbackDialogOpen} onOpenChange={setIsRollbackDialogOpen}>
                    <AlertDialogTrigger asChild>
                      <Button variant="destructive" size="sm" disabled={isLoading}>
                        <RotateCcw className="mr-2 h-4 w-4" />
                        Rollback to v{selectedVersion.version_number}
                      </Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Are you sure?</AlertDialogTitle>
                        <AlertDialogDescription>
                          This will create a NEW version (v{Math.max(...versions.map(v => v.version_number), 0) + 1}) with the content of version {selectedVersion.version_number}.
                          History is never deleted.
                        </AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancel</AlertDialogCancel>
                        <AlertDialogAction onClick={handleRollback}>
                          Confirm Rollback
                        </AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                </div>

                <div className="flex-1 border rounded-md bg-muted/30 p-4 font-mono text-sm overflow-auto">
                  {/* Diff Viewer */}
                  <pre className="whitespace-pre-wrap break-all">
                    {diffChanges ? (
                      diffChanges.map((part, index) => {
                        const colorClass = part.added
                          ? "bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300 block w-full"
                          : part.removed
                          ? "bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300 block w-full select-none opacity-70"
                          : "text-foreground";
                        
                        // Render each line to ensure block display works for background colors
                        return (
                          <span key={index} className={colorClass}>
                            {part.value}
                          </span>
                        );
                      })
                    ) : (
                      <div className="flex items-center justify-center h-full text-muted-foreground">
                        Content not loaded
                      </div>
                    )}
                  </pre>
                </div>
              </>
            ) : (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                <FileCode className="h-12 w-12 mb-4 opacity-20" />
                <p>Select a version to view details</p>
              </div>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
