"use client";

import { useQuery } from "@tanstack/react-query";
import { credentialsApi } from "@/lib/api/credentials";
import type { Credential } from "@/types/credential";
import { CREDENTIAL_TYPES } from "@/types/credential";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Key,
  Users,
  Server,
  MapPin,
  Building2,
  Loader2,
  AlertCircle,
} from "lucide-react";

interface CredentialDetailDialogProps {
  credential: Credential | null;
  open: boolean;
  onClose: () => void;
}

export function CredentialDetailDialog({
  credential,
  open,
  onClose,
}: CredentialDetailDialogProps) {
  // Fetch associations when dialog is open
  const {
    data: associations,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["credential-associations", credential?.id],
    queryFn: () => credentialsApi.getAssociations(credential!.id),
    enabled: open && !!credential?.id,
    staleTime: 30000,
  });

  const getCredentialTypeLabel = (type: string) => {
    return CREDENTIAL_TYPES.find((t) => t.value === type)?.label || type;
  };

  const getGroupTypeColor = (type: string) => {
    switch (type) {
      case "region":
        return "bg-blue-500/10 text-blue-500 border-blue-500/20";
      case "site":
        return "bg-green-500/10 text-green-500 border-green-500/20";
      default:
        return "bg-gray-500/10 text-gray-500 border-gray-500/20";
    }
  };

  return (
    <Dialog open={open} onOpenChange={(isOpen) => !isOpen && onClose()}>
      <DialogContent className="max-w-2xl max-h-[85vh]">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Key className="h-5 w-5" />
            {credential?.name}
          </DialogTitle>
          <DialogDescription>
            Credential associations and usage overview
          </DialogDescription>
        </DialogHeader>

        {/* Credential Info */}
        {credential && (
          <div className="flex items-center gap-4 p-4 bg-muted/50 rounded-lg">
            <div className="flex-1">
              <div className="flex items-center gap-2 mb-1">
                <Badge variant="outline">
                  {getCredentialTypeLabel(credential.credential_type)}
                </Badge>
                {credential.username && (
                  <span className="text-muted-foreground">
                    @{credential.username}
                  </span>
                )}
              </div>
              {typeof credential.metadata?.service_name === 'string' && (
                <Badge variant="secondary" className="text-xs">
                  {credential.metadata.service_name}
                </Badge>
              )}
            </div>
          </div>
        )}

        <Separator />

        {/* Loading State */}
        {isLoading && (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
            <span className="ml-2 text-muted-foreground">
              Loading associations...
            </span>
          </div>
        )}

        {/* Error State */}
        {error && (
          <div className="flex items-center gap-2 p-4 bg-destructive/10 text-destructive rounded-lg">
            <AlertCircle className="h-5 w-5" />
            <span>Failed to load associations</span>
          </div>
        )}

        {/* Associations Content */}
        {associations && (
          <ScrollArea className="max-h-[50vh]">
            <div className="space-y-6 pr-4">
              {/* Summary */}
              <div className="grid grid-cols-3 gap-4">
                <div className="p-4 bg-muted/30 rounded-lg text-center">
                  <div className="text-2xl font-bold">
                    {associations.summary.total_groups}
                  </div>
                  <div className="text-sm text-muted-foreground">Groups</div>
                </div>
                <div className="p-4 bg-muted/30 rounded-lg text-center">
                  <div className="text-2xl font-bold">
                    {associations.summary.total_devices_via_groups}
                  </div>
                  <div className="text-sm text-muted-foreground">
                    Devices via Groups
                  </div>
                </div>
                <div className="p-4 bg-muted/30 rounded-lg text-center">
                  <div className="text-2xl font-bold">
                    {associations.summary.total_direct_devices}
                  </div>
                  <div className="text-sm text-muted-foreground">
                    Direct Devices
                  </div>
                </div>
              </div>

              {/* Associated Groups */}
              <div>
                <h4 className="font-medium mb-3 flex items-center gap-2">
                  <Users className="h-4 w-4" />
                  Associated Groups ({associations.groups.length})
                </h4>
                {associations.groups.length === 0 ? (
                  <p className="text-muted-foreground text-sm py-2">
                    No groups associated with this credential
                  </p>
                ) : (
                  <div className="space-y-2">
                    {associations.groups.map((group) => (
                      <div
                        key={group.id}
                        className="flex items-center justify-between p-3 border rounded-lg hover:bg-muted/50 transition-colors"
                      >
                        <div className="flex items-center gap-3">
                          {group.group_type === "region" ? (
                            <MapPin className="h-4 w-4 text-blue-500" />
                          ) : group.group_type === "site" ? (
                            <Building2 className="h-4 w-4 text-green-500" />
                          ) : (
                            <Users className="h-4 w-4 text-gray-500" />
                          )}
                          <div>
                            <div className="font-medium">{group.name}</div>
                            {group.description && (
                              <div className="text-sm text-muted-foreground">
                                {group.description}
                              </div>
                            )}
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge
                            variant="outline"
                            className={getGroupTypeColor(group.group_type)}
                          >
                            {group.group_type}
                          </Badge>
                          <Badge variant="secondary">
                            {group.device_count} devices
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Direct Devices */}
              <div>
                <h4 className="font-medium mb-3 flex items-center gap-2">
                  <Server className="h-4 w-4" />
                  Direct Devices ({associations.direct_devices.length})
                </h4>
                {associations.direct_devices.length === 0 ? (
                  <p className="text-muted-foreground text-sm py-2">
                    No devices directly associated with this credential
                  </p>
                ) : (
                  <div className="space-y-2">
                    {associations.direct_devices.map((device) => (
                      <div
                        key={device.id}
                        className="flex items-center justify-between p-3 border rounded-lg hover:bg-muted/50 transition-colors"
                      >
                        <div className="flex items-center gap-3">
                          <Server className="h-4 w-4 text-muted-foreground" />
                          <div>
                            <div className="font-medium">{device.hostname}</div>
                            <div className="text-sm text-muted-foreground font-mono">
                              {device.ip_address}
                            </div>
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          {device.region && (
                            <Badge variant="outline">{device.region}</Badge>
                          )}
                          {device.site_id && (
                            <Badge variant="secondary" className="font-mono">
                              {device.site_id}
                            </Badge>
                          )}
                          <Badge
                            variant={device.is_active ? "default" : "secondary"}
                            className={
                              device.is_active
                                ? "bg-green-500"
                                : "bg-gray-500"
                            }
                          >
                            {device.is_active ? "Active" : "Inactive"}
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </ScrollArea>
        )}
      </DialogContent>
    </Dialog>
  );
}
