"use client";

import { useState, useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { devicesApi } from "@/lib/api/devices";
import type { ImportDevicesResponse } from "@/types/device";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { toast } from "sonner";
import {
  Upload,
  FileJson,
  FileSpreadsheet,
  Loader2,
  CheckCircle2,
  XCircle,
  AlertCircle,
} from "lucide-react";

interface DeviceImportProps {
  open: boolean;
  onClose: () => void;
}

export function DeviceImport({ open, onClose }: DeviceImportProps) {
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [fileType, setFileType] = useState<"csv" | "json">("csv");
  const [fileContent, setFileContent] = useState("");
  const [importResult, setImportResult] =
    useState<ImportDevicesResponse | null>(null);

  // Import mutation
  const importMutation = useMutation({
    mutationFn: devicesApi.import,
    onSuccess: (data) => {
      setImportResult(data);
      queryClient.invalidateQueries({ queryKey: ["devices"] });

      if (data.total_errors === 0) {
        toast.success(`Successfully imported ${data.total_created} devices`);
      } else {
        toast.warning(
          `Import completed: ${data.total_created} succeeded, ${data.total_errors} failed`
        );
      }
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to import devices");
    },
  });

  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = (e) => {
      const content = e.target?.result as string;
      setFileContent(content);
    };
    reader.readAsText(file);
  };

  const handleImport = () => {
    if (!fileContent.trim()) {
      toast.error("Please select a file or enter content");
      return;
    }

    importMutation.mutate({
      content: fileContent,
      format: fileType,
    });
  };

  const handleClose = () => {
    setFileContent("");
    setImportResult(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
    onClose();
  };

  const csvExample = `hostname,ip_address,device_type,vendor,location,tags
switch-01,192.168.1.1,cisco,cisco,Data Center A,"production,core"
router-01,192.168.1.2,cisco,cisco,Data Center A,"production,edge"
ap-01,192.168.1.10,mist,juniper,Office,"wifi,access"`;

  const jsonExample = `[
  {
    "hostname": "switch-01",
    "ip_address": "192.168.1.1",
    "device_type": "cisco",
    "vendor": "cisco",
    "location": "Data Center A",
    "tags": ["production", "core"]
  },
  {
    "hostname": "router-01",
    "ip_address": "192.168.1.2",
    "device_type": "cisco",
    "vendor": "cisco",
    "location": "Data Center A",
    "tags": ["production", "edge"]
  }
]`;

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-4xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Import Devices</DialogTitle>
          <DialogDescription>
            Batch import device information from CSV or JSON files
          </DialogDescription>
        </DialogHeader>

        <Tabs
          value={fileType}
          onValueChange={(value) => setFileType(value as "csv" | "json")}
        >
          <TabsList className="grid w-full grid-cols-2">
            <TabsTrigger value="csv">
              <FileSpreadsheet className="mr-2 h-4 w-4" />
              CSV Format
            </TabsTrigger>
            <TabsTrigger value="json">
              <FileJson className="mr-2 h-4 w-4" />
              JSON Format
            </TabsTrigger>
          </TabsList>

          <TabsContent value="csv" className="space-y-4">
            <div>
              <h4 className="text-sm font-medium mb-2">
                CSV Format Instructions
              </h4>
              <p className="text-sm text-muted-foreground mb-2">
                First row must be field names, required fields: hostname,
                ip_address, device_type, vendor
              </p>
              <p className="text-sm text-muted-foreground mb-2">
                Optional fields: location, tags (separate multiple tags with
                commas)
              </p>
              <div className="rounded-md bg-muted p-3">
                <pre className="text-xs overflow-x-auto">{csvExample}</pre>
              </div>
            </div>

            <div>
              <label className="text-sm font-medium mb-2 block">
                Select CSV file or paste content directly
              </label>
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv"
                onChange={handleFileSelect}
                className="mb-2"
              />
              <Textarea
                placeholder="Or paste CSV content directly..."
                value={fileContent}
                onChange={(e) => setFileContent(e.target.value)}
                rows={10}
                className="font-mono text-xs"
              />
            </div>
          </TabsContent>

          <TabsContent value="json" className="space-y-4">
            <div>
              <h4 className="text-sm font-medium mb-2">
                JSON Format Instructions
              </h4>
              <p className="text-sm text-muted-foreground mb-2">
                Must be an array of device objects, each object must contain:
                hostname, ip_address, device_type, vendor
              </p>
              <p className="text-sm text-muted-foreground mb-2">
                Optional fields: location, tags (array format)
              </p>
              <div className="rounded-md bg-muted p-3">
                <pre className="text-xs overflow-x-auto">{jsonExample}</pre>
              </div>
            </div>

            <div>
              <label className="text-sm font-medium mb-2 block">
                Select JSON file or paste content directly
              </label>
              <input
                ref={fileInputRef}
                type="file"
                accept=".json"
                onChange={handleFileSelect}
                className="mb-2"
              />
              <Textarea
                placeholder="Or paste JSON content directly..."
                value={fileContent}
                onChange={(e) => setFileContent(e.target.value)}
                rows={10}
                className="font-mono text-xs"
              />
            </div>
          </TabsContent>
        </Tabs>

        {/* Import Result */}
        {importResult && (
          <div className="space-y-4 border-t pt-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-medium">Import Result</h4>
              <div className="flex items-center gap-2">
                <Badge variant="default" className="bg-green-500">
                  <CheckCircle2 className="mr-1 h-3 w-3" />
                  Success: {importResult.total_created}
                </Badge>
                {importResult.total_errors > 0 && (
                  <Badge variant="destructive">
                    <XCircle className="mr-1 h-3 w-3" />
                    Failed: {importResult.total_errors}
                  </Badge>
                )}
              </div>
            </div>

            {importResult.errors.length > 0 && (
              <div>
                <h5 className="text-sm font-medium mb-2 flex items-center gap-2">
                  <AlertCircle className="h-4 w-4 text-destructive" />
                  Error Details
                </h5>
                <ScrollArea className="h-[200px] rounded-md border p-4">
                  <div className="space-y-2">
                    {importResult.errors.map((error: any, index: number) => (
                      <div
                        key={index}
                        className="text-sm border-l-2 border-destructive pl-3 py-1"
                      >
                        <p className="font-medium">
                          Error {index + 1}
                          {error.hostname && ` (${error.hostname})`}
                        </p>
                        <p className="text-destructive">
                          {error.message || JSON.stringify(error)}
                        </p>
                      </div>
                    ))}
                  </div>
                </ScrollArea>
              </div>
            )}
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={handleClose}>
            {importResult ? "Close" : "Cancel"}
          </Button>
          {!importResult && (
            <Button
              onClick={handleImport}
              disabled={importMutation.isPending || !fileContent.trim()}
            >
              {importMutation.isPending && (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              )}
              <Upload className="mr-2 h-4 w-4" />
              Start Import
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
