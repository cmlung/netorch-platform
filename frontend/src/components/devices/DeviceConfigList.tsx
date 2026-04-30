import React, { useState, useEffect, useCallback } from 'react';
import { format } from 'date-fns';
import { FileText, Download, GitCompare, Loader2, CheckCircle2, AlertCircle, Equal } from 'lucide-react';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Checkbox } from '@/components/ui/checkbox';
import { toast } from 'sonner';
import { configsApi } from '@/lib/api/configs';
import { DeviceConfig, ConfigDiff } from '@/types/config';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';

interface DeviceConfigListProps {
  deviceId: string;
}

export function DeviceConfigList({ deviceId }: DeviceConfigListProps) {
  const [configs, setConfigs] = useState<DeviceConfig[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isBackingUp, setIsBackingUp] = useState(false);
  const [selectedConfig, setSelectedConfig] = useState<DeviceConfig | null>(null);
  const [selectedForDiff, setSelectedForDiff] = useState<string[]>([]);
  const [diffResult, setDiffResult] = useState<ConfigDiff | null>(null);
  const [isDiffOpen, setIsDiffOpen] = useState(false);
  const [pendingBackupId, setPendingBackupId] = useState<string | null>(null);
  const [errorDetails, setErrorDetails] = useState<string | null>(null);

  const fetchConfigs = useCallback(async (silent = false) => {
    try {
      if (!silent) setIsLoading(true);
      const data = await configsApi.list(deviceId);
      setConfigs(data);
    } catch (error) {
      console.error('Failed to fetch configs:', error);
      if (!silent) toast.error('Failed to load configuration history');
    } finally {
      if (!silent) setIsLoading(false);
    }
  }, [deviceId]);

  useEffect(() => {
    if (deviceId) {
      fetchConfigs();
    }
  }, [deviceId, fetchConfigs]);

  // Polling for pending backups
  useEffect(() => {
    const hasPending = configs.some(c => c.status === 'pending');
    
    // Check pending backup status for toast notification
    if (pendingBackupId) {
      const backupConfig = configs.find(c => c.id === pendingBackupId);
      if (backupConfig) {
        if (backupConfig.status === 'success') {
          toast.success('Backup completed successfully');
          setPendingBackupId(null);
        } else if (backupConfig.status === 'unchanged') {
          toast.success('Config unchanged — no new backup needed');
          setPendingBackupId(null);
        } else if (backupConfig.status === 'failed') {
          toast.error(`Backup failed: ${backupConfig.error_message || 'Unknown error'}`);
          setPendingBackupId(null);
        }
      }
    }

    if (hasPending) {
      const interval = setInterval(() => fetchConfigs(true), 2000);
      return () => clearInterval(interval);
    }
  }, [configs, pendingBackupId, fetchConfigs]);

  const handleBackup = async () => {
    try {
      setIsBackingUp(true);
      const newConfig = await configsApi.createBackup(deviceId);
      setPendingBackupId(newConfig.id);
      toast.success('Backup started');
      await fetchConfigs(true);
    } catch (error) {
      console.error('Backup failed:', error);
      toast.error('Failed to trigger backup');
    } finally {
      setIsBackingUp(false);
    }
  };

  const handleViewConfig = async (configId: string) => {
    try {
      const config = await configsApi.get(configId);
      setSelectedConfig(config);
    } catch (error) {
      console.error('Failed to load config:', error);
      toast.error('Failed to load configuration content');
    }
  };

  const handleDiffSelection = (configId: string) => {
    setSelectedForDiff(prev => {
      if (prev.includes(configId)) {
        return prev.filter(id => id !== configId);
      }
      if (prev.length >= 2) {
        toast.warning('You can only compare 2 configurations');
        return prev;
      }
      return [...prev, configId];
    });
  };

  const handleCompare = async () => {
    if (selectedForDiff.length !== 2) return;
    
    const config1 = configs.find(c => c.id === selectedForDiff[0]);
    const config2 = configs.find(c => c.id === selectedForDiff[1]);
    
    if (!config1 || !config2) return;
    
    const [left, right] = new Date(config1.created_at) < new Date(config2.created_at) 
      ? [config1, config2] 
      : [config2, config1];

    try {
      const diff = await configsApi.getDiff(left.id, right.id);
      setDiffResult(diff);
      setIsDiffOpen(true);
    } catch (error) {
      console.error('Diff failed:', error);
      toast.error('Failed to generate diff');
    }
  };

  const getStatusIcon = (config: DeviceConfig) => {
    switch (config.status) {
      case 'pending':
        return <Loader2 className="h-4 w-4 animate-spin text-blue-500" />;
      case 'failed':
        return (
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <button 
                  onClick={() => setErrorDetails(config.error_message || 'Unknown error')}
                  className="cursor-pointer hover:opacity-80 transition-opacity"
                >
                  <AlertCircle className="h-4 w-4 text-destructive" />
                </button>
              </TooltipTrigger>
              <TooltipContent>
                <p>Click to view error details</p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
        );
      case 'success':
        return <CheckCircle2 className="h-4 w-4 text-green-500" />;
      case 'unchanged':
        return (
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger>
                <Equal className="h-4 w-4 text-muted-foreground" />
              </TooltipTrigger>
              <TooltipContent>
                <p>Config unchanged</p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
        );
      default:
        // Fallback for legacy records without status (though DB default is success)
        return <CheckCircle2 className="h-4 w-4 text-green-500" />;
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h3 className="text-lg font-semibold">Configuration History</h3>
        <div className="flex gap-2">
          {selectedForDiff.length === 2 && (
            <Button variant="secondary" size="sm" onClick={handleCompare}>
              <GitCompare className="mr-2 h-4 w-4" />
              Compare ({selectedForDiff.length})
            </Button>
          )}
          <Button onClick={handleBackup} disabled={isBackingUp} size="sm">
            {isBackingUp ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Download className="mr-2 h-4 w-4" />
            )}
            Backup Now
          </Button>
        </div>
      </div>

      <div className="border rounded-md">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-[50px]">Diff</TableHead>
              <TableHead className="w-[50px]">Status</TableHead>
              <TableHead>Date</TableHead>
              <TableHead>Hash</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={5} className="text-center py-8">
                  <Loader2 className="h-6 w-6 animate-spin mx-auto" />
                </TableCell>
              </TableRow>
            ) : configs.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5} className="text-center py-8 text-muted-foreground">
                  No backups found
                </TableCell>
              </TableRow>
            ) : (
              configs.map((config) => (
                <TableRow key={config.id}>
                  <TableCell>
                    <Checkbox
                      checked={selectedForDiff.includes(config.id)}
                      onCheckedChange={() => handleDiffSelection(config.id)}
                      disabled={config.status !== 'success'}
                    />
                  </TableCell>
                  <TableCell>
                    {getStatusIcon(config)}
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-col">
                      <span className="font-medium">
                        {format(new Date(config.created_at), 'MMM d, yyyy HH:mm:ss')}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {format(new Date(config.created_at), 'PPP')}
                      </span>
                    </div>
                  </TableCell>
                  <TableCell>
                    <code className="bg-muted px-1 py-0.5 rounded text-xs">
                      {config.config_hash.substring(0, 8)}
                    </code>
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => handleViewConfig(config.id)}
                      disabled={config.status !== 'success'}
                    >
                      <FileText className="h-4 w-4" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Config Viewer Dialog */}
      <Dialog open={!!selectedConfig} onOpenChange={(open) => !open && setSelectedConfig(null)}>
        <DialogContent className="max-w-4xl h-[80vh] flex flex-col">
          <DialogHeader>
            <DialogTitle>Configuration View</DialogTitle>
          </DialogHeader>
          <div className="flex-1 min-h-0 border rounded-md bg-muted/30 p-4 overflow-auto">
            <pre className="text-xs font-mono whitespace-pre-wrap">
              {selectedConfig?.content}
            </pre>
          </div>
        </DialogContent>
      </Dialog>

      {/* Diff Viewer Dialog */}
      <Dialog open={isDiffOpen} onOpenChange={setIsDiffOpen}>
        <DialogContent className="max-w-5xl h-[85vh] flex flex-col">
          <DialogHeader>
            <DialogTitle>Configuration Diff</DialogTitle>
          </DialogHeader>
          <div className="flex-1 min-h-0 border rounded-md bg-muted/30 p-4 overflow-auto">
             {/* Simple diff view for now, could be enhanced with a library like react-diff-viewer */}
            <pre className="text-xs font-mono whitespace-pre-wrap">
              {diffResult?.diff_content}
            </pre>
          </div>
        </DialogContent>
      </Dialog>

      {/* Error Details Dialog */}
      <Dialog open={!!errorDetails} onOpenChange={(open) => !open && setErrorDetails(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle className="text-destructive flex items-center gap-2">
              <AlertCircle className="h-5 w-5" />
              Backup Failed
            </DialogTitle>
          </DialogHeader>
          <div className="p-4 bg-destructive/10 rounded-md text-destructive-foreground text-sm whitespace-pre-wrap break-words">
            {errorDetails}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
