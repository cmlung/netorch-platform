"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { devicesApi } from "@/lib/api/devices";
import { credentialsApi } from "@/lib/api/credentials";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ScrollArea } from "@/components/ui/scroll-area";
import { toast } from "sonner";
import { Key, Loader2, CheckCircle2, XCircle, AlertCircle } from "lucide-react";

interface BatchCredentialAssociationProps {
  selectedDeviceIds: Set<string>;
  open: boolean;
  onClose: () => void;
}

interface AssociationResult {
  deviceId: string;
  deviceName: string;
  status: "pending" | "success" | "error" | "skipped";
  message?: string;
}

export function BatchCredentialAssociation({
  selectedDeviceIds,
  open,
  onClose,
}: BatchCredentialAssociationProps) {
  const queryClient = useQueryClient();
  const [selectedCredentialId, setSelectedCredentialId] = useState<string>("");
  const [isProcessing, setIsProcessing] = useState(false);
  const [results, setResults] = useState<AssociationResult[]>([]);
  const [progress, setProgress] = useState(0);

  // Fetch all credentials
  const { data: credentialsData, isLoading: isLoadingCredentials } = useQuery({
    queryKey: ["credentials", { page: 1, page_size: 100 }],
    queryFn: () => credentialsApi.list({ page: 1, page_size: 100 }),
    enabled: open,
  });

  // Fetch selected devices
  const { data: devicesData } = useQuery({
    queryKey: ["devices", { page: 1, page_size: 100 }],
    queryFn: () => devicesApi.list({ page: 1, page_size: 100 }),
    enabled: open,
  });

  const selectedDevices =
    devicesData?.data.filter((d) => selectedDeviceIds.has(d.id)) || [];

  const handleBatchAssociate = async () => {
    if (!selectedCredentialId) {
      toast.error("Please select a credential");
      return;
    }

    if (selectedDevices.length === 0) {
      toast.error("No devices selected");
      return;
    }

    setIsProcessing(true);
    setProgress(0);

    const initialResults: AssociationResult[] = selectedDevices.map(
      (device) => ({
        deviceId: device.id,
        deviceName: device.hostname,
        status: "pending",
      })
    );
    setResults(initialResults);

    let successCount = 0;
    let errorCount = 0;
    let skippedCount = 0;

    for (let i = 0; i < selectedDevices.length; i++) {
      const device = selectedDevices[i];

      try {
        // Check if already associated (including inherited credentials)
        const isAlreadyAssociated = device.credentials_with_source?.some(
          (cws) => cws.credential.id === selectedCredentialId
        );

        if (isAlreadyAssociated) {
          setResults((prev) =>
            prev.map((r) =>
              r.deviceId === device.id
                ? {
                    ...r,
                    status: "skipped",
                    message: "Already associated with this credential",
                  }
                : r
            )
          );
          skippedCount++;
        } else {
          await devicesApi.associateCredential(device.id, selectedCredentialId);
          setResults((prev) =>
            prev.map((r) =>
              r.deviceId === device.id
                ? {
                    ...r,
                    status: "success",
                    message: "Associated successfully",
                  }
                : r
            )
          );
          successCount++;
        }
      } catch (error: any) {
        setResults((prev) =>
          prev.map((r) =>
            r.deviceId === device.id
              ? {
                  ...r,
                  status: "error",
                  message: error.message || "Association failed",
                }
              : r
          )
        );
        errorCount++;
      }

      setProgress(((i + 1) / selectedDevices.length) * 100);
    }

    setIsProcessing(false);

    // Invalidate queries
    queryClient.invalidateQueries({ queryKey: ["devices"] });

    // Show summary toast
    if (errorCount === 0 && skippedCount === 0) {
      toast.success(`Successfully associated ${successCount} devices`);
    } else {
      toast.info(
        `Completed: ${successCount} succeeded, ${skippedCount} skipped, ${errorCount} failed`
      );
    }
  };

  const handleClose = () => {
    setSelectedCredentialId("");
    setResults([]);
    setProgress(0);
    setIsProcessing(false);
    onClose();
  };

  const getStatusIcon = (status: AssociationResult["status"]) => {
    switch (status) {
      case "success":
        return <CheckCircle2 className="h-4 w-4 text-green-600" />;
      case "error":
        return <XCircle className="h-4 w-4 text-red-600" />;
      case "skipped":
        return <AlertCircle className="h-4 w-4 text-yellow-600" />;
      case "pending":
        return (
          <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
        );
    }
  };

  const getStatusColor = (status: AssociationResult["status"]) => {
    switch (status) {
      case "success":
        return "text-green-600";
      case "error":
        return "text-red-600";
      case "skipped":
        return "text-yellow-600";
      case "pending":
        return "text-muted-foreground";
    }
  };

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-3xl max-h-[80vh]">
        <DialogHeader>
          <DialogTitle>Batch Associate Credential</DialogTitle>
          <DialogDescription>
            Batch associate credential for {selectedDevices.length} devices
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-6">
          {/* Credential Selection */}
          {!isProcessing && results.length === 0 && (
            <div>
              <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
                <Key className="h-4 w-4" />
                Select Credential
              </h3>
              <Select
                value={selectedCredentialId}
                onValueChange={setSelectedCredentialId}
                disabled={isLoadingCredentials}
              >
                <SelectTrigger>
                  <SelectValue placeholder="Select credential to associate" />
                </SelectTrigger>
                <SelectContent>
                  {isLoadingCredentials ? (
                    <SelectItem value="loading" disabled>
                      Loading...
                    </SelectItem>
                  ) : credentialsData?.data.length === 0 ? (
                    <SelectItem value="none" disabled>
                      No credentials available
                    </SelectItem>
                  ) : (
                    credentialsData?.data.map((credential) => (
                      <SelectItem key={credential.id} value={credential.id}>
                        <div className="flex items-center gap-2">
                          <span>{credential.name}</span>
                          <Badge variant="outline" className="text-xs">
                            {credential.credential_type}
                          </Badge>
                        </div>
                      </SelectItem>
                    ))
                  )}
                </SelectContent>
              </Select>
            </div>
          )}

          {/* Selected Devices Preview */}
          {!isProcessing && results.length === 0 && (
            <div>
              <h3 className="text-sm font-semibold mb-3">
                Selected Devices ({selectedDevices.length})
              </h3>
              <ScrollArea className="h-[200px] rounded-md border p-4">
                <div className="space-y-2">
                  {selectedDevices.map((device) => (
                    <div
                      key={device.id}
                      className="flex items-center justify-between text-sm"
                    >
                      <span className="font-medium">{device.hostname}</span>
                      <span className="text-muted-foreground">
                        {device.ip_address}
                      </span>
                    </div>
                  ))}
                </div>
              </ScrollArea>
            </div>
          )}

          {/* Progress */}
          {(isProcessing || results.length > 0) && (
            <div className="space-y-4">
              <div>
                <div className="flex items-center justify-between mb-2">
                  <h3 className="text-sm font-semibold">Processing Progress</h3>
                  <span className="text-sm text-muted-foreground">
                    {Math.round(progress)}%
                  </span>
                </div>
                <Progress value={progress} />
              </div>

              {/* Results */}
              <div>
                <h3 className="text-sm font-semibold mb-3">
                  Processing Results
                </h3>
                <ScrollArea className="h-[300px] rounded-md border p-4">
                  <div className="space-y-2">
                    {results.map((result) => (
                      <div
                        key={result.deviceId}
                        className="flex items-start gap-3 text-sm"
                      >
                        {getStatusIcon(result.status)}
                        <div className="flex-1">
                          <p className="font-medium">{result.deviceName}</p>
                          {result.message && (
                            <p
                              className={`text-xs ${getStatusColor(result.status)}`}
                            >
                              {result.message}
                            </p>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </ScrollArea>
              </div>
            </div>
          )}
        </div>

        <DialogFooter>
          {!isProcessing && results.length === 0 ? (
            <>
              <Button variant="outline" onClick={handleClose}>
                Cancel
              </Button>
              <Button
                onClick={handleBatchAssociate}
                disabled={!selectedCredentialId || selectedDevices.length === 0}
              >
                Start Association
              </Button>
            </>
          ) : (
            <Button onClick={handleClose} disabled={isProcessing}>
              {isProcessing ? "Processing..." : "Close"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
