"use client";

import { useState, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { devicesApi } from "@/lib/api/devices";
import type { Device } from "@/types/device";
import { DEVICE_TYPES, VENDORS } from "@/types/device";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { DeviceCredentialManager } from "./DeviceCredentialManager";
import { DeviceConfigList } from "./DeviceConfigList";
import { toast } from "sonner";
import {
  Server,
  Network,
  MapPin,
  Tag,
  Calendar,
  Wifi,
  WifiOff,
  Key,
  Users,
  Loader2,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AuditLogTable } from "@/components/audit-logs/AuditLogTable";

interface DeviceDetailDialogProps {
  device: Device | null;
  open: boolean;
  onClose: () => void;
}

export function DeviceDetailDialog({
  device,
  open,
  onClose,
}: DeviceDetailDialogProps) {
  const [isTesting, setIsTesting] = useState(false);
  const [credentialManagerOpen, setCredentialManagerOpen] = useState(false);
  const [selectedCredentialId, setSelectedCredentialId] = useState<string>("");
  const [testResult, setTestResult] = useState<{
    success: boolean;
    message: string;
    latency_ms?: number;
    device_info?: Record<string, any>;
    warnings?: string[];
  } | null>(null);

  // Reset test result when device changes
  useEffect(() => {
    setTestResult(null);
    setSelectedCredentialId("");
  }, [device?.id]);

  // Fetch device details
  const { data: deviceDetails, isLoading } = useQuery({
    queryKey: ["devices", device?.id],
    queryFn: () => devicesApi.get(device!.id),
    enabled: !!device?.id && open,
    refetchOnMount: "always", // Always refetch when dialog opens
  });

  // Test connection mutation
  const testConnectionMutation = useMutation({
    mutationFn: devicesApi.testConnection,
    onSuccess: (data) => {
      setTestResult(data);
      if (data.success) {
        toast.success("Connection test successful");
      } else {
        toast.error("Connection test failed");
      }
    },
    onError: (error: any) => {
      setTestResult({
        success: false,
        message: error.message || "Connection test failed",
      });
      toast.error(error.message || "Connection test failed");
    },
    onSettled: () => {
      setIsTesting(false);
    },
  });

  const handleTestConnection = () => {
    if (!device) return;

    setIsTesting(true);
    setTestResult(null);

    testConnectionMutation.mutate({
      device_id: device.id,
      credential_id:
        selectedCredentialId && selectedCredentialId !== "__default__"
          ? selectedCredentialId
          : undefined,
    });
  };

  const getDeviceTypeLabel = (type: string) => {
    return DEVICE_TYPES.find((t) => t.value === type)?.label || type;
  };

  const getVendorLabel = (vendor: string) => {
    return VENDORS.find((v) => v.value === vendor)?.label || vendor;
  };

  if (!device) return null;

  const displayDevice = deviceDetails || device;

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="max-w-3xl h-[90vh] flex flex-col p-0 gap-0">
        <div className="p-6 pb-4 shrink-0">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Server className="h-5 w-5" />
              {displayDevice.hostname}
            </DialogTitle>
            <DialogDescription>Device Details</DialogDescription>
          </DialogHeader>
        </div>

        {isLoading ? (
          <div className="flex items-center justify-center py-8 flex-1">
            <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
          </div>
        ) : (
          <Tabs
            defaultValue="details"
            className="w-full flex flex-col flex-1 min-h-0"
          >
            <div className="px-6 pb-4 shrink-0">
              <TabsList className="grid w-full grid-cols-3">
                <TabsTrigger value="details">Details</TabsTrigger>
                <TabsTrigger value="config">Configuration</TabsTrigger>
                <TabsTrigger value="audit">Audit Logs</TabsTrigger>
              </TabsList>
            </div>

            <TabsContent
              value="details"
              className="mt-0 flex-1 min-h-0 flex flex-col data-[state=inactive]:hidden"
            >
              <ScrollArea className="flex-1">
                <div className="space-y-6 p-6 pt-0">
                  {/* Basic Information */}
                  <div>
                    <h3 className="text-lg font-semibold mb-4">
                      Basic Information
                    </h3>
                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-1">
                        <p className="text-sm text-muted-foreground flex items-center gap-2">
                          <Server className="h-4 w-4" />
                          Hostname
                        </p>
                        <p className="font-medium">{displayDevice.hostname}</p>
                      </div>

                      <div className="space-y-1">
                        <p className="text-sm text-muted-foreground flex items-center gap-2">
                          <Network className="h-4 w-4" />
                          IP Address / Hostname
                        </p>
                        <p className="font-mono">{displayDevice.ip_address}</p>
                      </div>

                      <div className="space-y-1">
                        <p className="text-sm text-muted-foreground">
                          Device Type
                        </p>
                        <Badge variant="outline">
                          {getDeviceTypeLabel(displayDevice.device_type)}
                        </Badge>
                      </div>

                      <div className="space-y-1">
                        <p className="text-sm text-muted-foreground">Vendor</p>
                        <p className="font-medium">
                          {getVendorLabel(displayDevice.vendor)}
                        </p>
                      </div>

                      {displayDevice.site_id && (
                        <div className="space-y-1">
                          <p className="text-sm text-muted-foreground">Site ID</p>
                          <Badge variant="outline" className="font-mono">
                            {displayDevice.site_id}
                          </Badge>
                        </div>
                      )}

                      {displayDevice.region && (
                        <div className="space-y-1">
                          <p className="text-sm text-muted-foreground">Region</p>
                          <Badge variant="secondary">
                            {displayDevice.region}
                          </Badge>
                        </div>
                      )}

                      {displayDevice.location && (
                        <div className="space-y-1">
                          <p className="text-sm text-muted-foreground flex items-center gap-2">
                            <MapPin className="h-4 w-4" />
                            Location
                          </p>
                          <p className="font-medium">
                            {displayDevice.location}
                          </p>
                        </div>
                      )}

                      <div className="space-y-1">
                        <p className="text-sm text-muted-foreground">Status</p>
                        <Badge
                          variant={
                            displayDevice.is_active ? "default" : "secondary"
                          }
                          className={
                            displayDevice.is_active
                              ? "bg-green-500 hover:bg-green-600"
                              : "bg-gray-500 hover:bg-gray-600"
                          }
                        >
                          <div className="flex items-center gap-1">
                            {displayDevice.is_active ? (
                              <Wifi className="h-3 w-3" />
                            ) : (
                              <WifiOff className="h-3 w-3" />
                            )}
                            {displayDevice.is_active ? "Active" : "Inactive"}
                          </div>
                        </Badge>
                      </div>
                    </div>
                  </div>

                  <Separator />

                  {/* Tags */}
                  {displayDevice.tags &&
                    Object.keys(displayDevice.tags).length > 0 && (
                      <>
                        <div>
                          <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                            <Tag className="h-5 w-5" />
                            Tags
                          </h3>
                          <div className="flex flex-wrap gap-2">
                            {Object.entries(displayDevice.tags).map(
                              ([key, value]) => (
                                <Badge key={key} variant="secondary">
                                  {key}: {value}
                                </Badge>
                              )
                            )}
                          </div>
                        </div>
                        <Separator />
                      </>
                    )}

                  {/* Credentials */}
                  <div>
                    <div className="flex items-center justify-between mb-4">
                      <h3 className="text-lg font-semibold flex items-center gap-2">
                        <Key className="h-5 w-5" />
                        Associated Credentials
                      </h3>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setCredentialManagerOpen(true)}
                      >
                        Manage Credentials
                      </Button>
                    </div>
                    {displayDevice.credentials_with_source &&
                    displayDevice.credentials_with_source.length > 0 ? (
                      <div className="space-y-4">
                        {/* Direct Credentials */}
                        {displayDevice.credentials_with_source.filter(
                          (cws) => cws.source === "direct"
                        ).length > 0 && (
                          <div>
                            <p className="text-sm font-medium text-muted-foreground mb-2">
                              Direct Association
                            </p>
                            <div className="space-y-2">
                              {displayDevice.credentials_with_source
                                .filter((cws) => cws.source === "direct")
                                .map((cws) => (
                                  <div
                                    key={cws.credential.id}
                                    className="flex items-center justify-between rounded-lg border p-3 bg-background"
                                  >
                                    <div>
                                      <p className="font-medium">
                                        {cws.credential.name}
                                      </p>
                                      <p className="text-sm text-muted-foreground">
                                        Type: {cws.credential.credential_type}
                                        {cws.credential.username &&
                                          ` | User: ${cws.credential.username}`}
                                      </p>
                                    </div>
                                    <Badge variant="default">Direct</Badge>
                                  </div>
                                ))}
                            </div>
                          </div>
                        )}

                        {/* Inherited Credentials */}
                        {displayDevice.credentials_with_source.filter(
                          (cws) => cws.source === "inherited"
                        ).length > 0 && (
                          <div>
                            <p className="text-sm font-medium text-muted-foreground mb-2">
                              Inherited from Groups
                            </p>
                            <div className="space-y-2">
                              {displayDevice.credentials_with_source
                                .filter((cws) => cws.source === "inherited")
                                .map((cws) => (
                                  <div
                                    key={cws.credential.id}
                                    className="flex items-center justify-between rounded-lg border p-3 bg-muted/30"
                                  >
                                    <div>
                                      <p className="font-medium">
                                        {cws.credential.name}
                                      </p>
                                      <p className="text-sm text-muted-foreground">
                                        Type: {cws.credential.credential_type}
                                        {cws.credential.username &&
                                          ` | User: ${cws.credential.username}`}
                                      </p>
                                      <p className="text-xs text-muted-foreground mt-1">
                                        From group: {cws.source_group_name}
                                      </p>
                                    </div>
                                    <Badge variant="secondary">Inherited</Badge>
                                  </div>
                                ))}
                            </div>
                          </div>
                        )}
                      </div>
                    ) : (
                      <p className="text-sm text-muted-foreground">
                        No credentials associated yet
                      </p>
                    )}
                  </div>

                  <Separator />

                  {/* Groups */}
                  <div>
                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                      <Users className="h-5 w-5" />
                      Member of Groups
                    </h3>
                    {displayDevice.groups && displayDevice.groups.length > 0 ? (
                      <div className="flex flex-wrap gap-2">
                        {displayDevice.groups.map((group) => (
                          <Badge key={group.id} variant="outline">
                            {group.name}
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <p className="text-sm text-muted-foreground">
                        Not a member of any group
                      </p>
                    )}
                  </div>

                  <Separator />

                  {/* Connection Test */}
                  <div>
                    <h3 className="text-lg font-semibold mb-4">
                      Connection Test
                    </h3>
                    <div className="space-y-3">
                      {/* Credential Selector */}
                      {displayDevice.credentials_with_source &&
                        displayDevice.credentials_with_source.length > 0 && (
                          <div>
                            <label className="text-sm font-medium mb-2 block">
                              Select Credential (optional, defaults to first
                              one)
                            </label>
                            <Select
                              value={selectedCredentialId}
                              onValueChange={setSelectedCredentialId}
                            >
                              <SelectTrigger>
                                <SelectValue placeholder="Use default (first credential)" />
                              </SelectTrigger>
                              <SelectContent>
                                <SelectItem value="__default__">
                                  Default (first credential)
                                </SelectItem>
                                {displayDevice.credentials_with_source
                                  .filter(
                                    (cws) => cws.source !== "excluded"
                                  )
                                  .map((cws) => (
                                    <SelectItem
                                      key={cws.credential.id}
                                      value={cws.credential.id}
                                    >
                                      <div className="flex items-center gap-2">
                                        <span>{cws.credential.name}</span>
                                        <Badge
                                          variant={
                                            cws.source === "direct"
                                              ? "default"
                                              : "secondary"
                                          }
                                          className="text-xs"
                                        >
                                          {cws.source === "direct"
                                            ? "Direct"
                                            : "Inherited"}
                                        </Badge>
                                      </div>
                                    </SelectItem>
                                  ))}
                              </SelectContent>
                            </Select>
                          </div>
                        )}

                      <Button
                        onClick={handleTestConnection}
                        disabled={isTesting}
                        variant="outline"
                        className="w-full"
                      >
                        {isTesting && (
                          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                        )}
                        {isTesting ? "Testing..." : "Test Connection"}
                      </Button>

                      {testResult && (
                        <div
                          className={`rounded-lg border p-4 ${
                            testResult.success
                              ? "border-green-500 bg-green-50 dark:bg-green-950/30"
                              : "border-red-500 bg-red-50 dark:bg-red-950/30"
                          }`}
                        >
                          <div className="flex items-start gap-3">
                            {testResult.success ? (
                              <CheckCircle2 className="h-5 w-5 text-green-600 dark:text-green-400 mt-0.5" />
                            ) : (
                              <XCircle className="h-5 w-5 text-red-600 dark:text-red-400 mt-0.5" />
                            )}
                            <div className="flex-1">
                              <p
                                className={`font-medium ${
                                  testResult.success
                                    ? "text-green-900 dark:text-green-100"
                                    : "text-red-900 dark:text-red-100"
                                }`}
                              >
                                {testResult.success
                                  ? "Connection Successful"
                                  : "Connection Failed"}
                              </p>
                              <p
                                className={`text-sm mt-1 ${
                                  testResult.success
                                    ? "text-green-700 dark:text-green-300"
                                    : "text-red-700 dark:text-red-300"
                                }`}
                              >
                                {testResult.message}
                              </p>

                              {/* Enhanced Results */}
                              {(testResult.latency_ms !== undefined ||
                                testResult.device_info ||
                                (testResult.warnings &&
                                  testResult.warnings.length > 0)) && (
                                <div className="mt-3 space-y-2">
                                  {/* Latency */}
                                  {testResult.latency_ms !== undefined &&
                                    testResult.latency_ms !== null && (
                                      <div className="flex items-center gap-2 text-sm">
                                        <span className="font-medium">
                                          Latency:
                                        </span>
                                        <span>
                                          {testResult.latency_ms.toFixed(2)} ms
                                        </span>
                                      </div>
                                    )}

                                  {/* Warnings */}
                                  {testResult.warnings &&
                                    testResult.warnings.length > 0 && (
                                      <div className="text-sm">
                                        <span className="font-medium text-yellow-600 dark:text-yellow-400">
                                          Warnings:
                                        </span>
                                        <ul className="list-disc list-inside mt-1 text-yellow-700 dark:text-yellow-300">
                                          {testResult.warnings.map((w, i) => (
                                            <li key={i}>{w}</li>
                                          ))}
                                        </ul>
                                      </div>
                                    )}

                                  {/* Device Info */}
                                  {testResult.device_info && (
                                    <div className="text-sm mt-2">
                                      <span className="font-medium block mb-1">
                                        Device Information:
                                      </span>
                                      <div className="bg-background/50 rounded p-2 text-xs font-mono overflow-auto max-h-60 border">
                                        <pre className="whitespace-pre-wrap break-words">
                                          {JSON.stringify(
                                            testResult.device_info,
                                            null,
                                            2
                                          )}
                                        </pre>
                                      </div>
                                    </div>
                                  )}
                                </div>
                              )}
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>

                  <Separator />

                  {/* Timestamps */}
                  <div>
                    <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
                      <Calendar className="h-5 w-5" />
                      Time Information
                    </h3>
                    <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-1">
                        <p className="text-sm text-muted-foreground">Created</p>
                        <p className="text-sm">
                          {formatDistanceToNow(
                            new Date(displayDevice.created_at),
                            {
                              addSuffix: true,
                            }
                          )}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {new Date(displayDevice.created_at).toLocaleString(
                            "en-US"
                          )}
                        </p>
                      </div>

                      <div className="space-y-1">
                        <p className="text-sm text-muted-foreground">Updated</p>
                        <p className="text-sm">
                          {formatDistanceToNow(
                            new Date(displayDevice.updated_at),
                            {
                              addSuffix: true,
                            }
                          )}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {new Date(displayDevice.updated_at).toLocaleString(
                            "en-US"
                          )}
                        </p>
                      </div>
                    </div>
                  </div>

                  {/* Metadata */}
                  {displayDevice.metadata &&
                    Object.keys(displayDevice.metadata).length > 0 && (
                      <>
                        <Separator />
                        <div>
                          <h3 className="text-lg font-semibold mb-4">
                            Additional Information (Metadata)
                          </h3>
                          <div className="rounded-lg border p-4 bg-muted/50">
                            <pre className="text-xs overflow-x-auto">
                              {JSON.stringify(displayDevice.metadata, null, 2)}
                            </pre>
                          </div>
                        </div>
                      </>
                    )}
                </div>
              </ScrollArea>
            </TabsContent>

            <TabsContent
              value="config"
              className="mt-0 flex-1 min-h-0 flex flex-col data-[state=inactive]:hidden"
            >
              <ScrollArea className="flex-1">
                <div className="p-6 pt-0">
                  <DeviceConfigList deviceId={device.id} />
                </div>
              </ScrollArea>
            </TabsContent>

            <TabsContent
              value="audit"
              className="mt-0 flex-1 min-h-0 flex flex-col data-[state=inactive]:hidden"
            >
              <ScrollArea className="flex-1">
                <div className="p-6 pt-0">
                  <AuditLogTable
                    resourceType="device"
                    resourceId={device.id}
                    showFilters={false}
                  />
                </div>
              </ScrollArea>
            </TabsContent>
          </Tabs>
        )}
      </DialogContent>

      {/* Credential Manager Dialog */}
      {device && (
        <DeviceCredentialManager
          device={device}
          open={credentialManagerOpen}
          onClose={() => setCredentialManagerOpen(false)}
        />
      )}
    </Dialog>
  );
}
