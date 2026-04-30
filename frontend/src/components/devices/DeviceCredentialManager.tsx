"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { devicesApi } from "@/lib/api/devices";
import { credentialsApi } from "@/lib/api/credentials";
import type { Device, CredentialWithSource } from "@/types/device";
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { toast } from "sonner";
import { showErrorToast } from "@/lib/toast-utils";
import { CredentialConfirmDialog } from "./CredentialConfirmDialog";
import {
  Key,
  Plus,
  Trash2,
  Loader2,
  ShieldOff,
  RefreshCw,
  ArrowRightLeft,
} from "lucide-react";

interface DeviceCredentialManagerProps {
  device: Device;
  open: boolean;
  onClose: () => void;
}

export function DeviceCredentialManager({
  device,
  open,
  onClose,
}: DeviceCredentialManagerProps) {
  const queryClient = useQueryClient();
  const [selectedCredentialId, setSelectedCredentialId] = useState<string>("");

  // Override dialog state
  const [overrideTarget, setOverrideTarget] =
    useState<CredentialWithSource | null>(null);
  const [overrideCredentialId, setOverrideCredentialId] = useState<string>("");
  const [overrideReason, setOverrideReason] = useState<string>("");

  // Exclude dialog state
  const [excludeTarget, setExcludeTarget] =
    useState<CredentialWithSource | null>(null);
  const [excludeReason, setExcludeReason] = useState<string>("");

  // Remove confirmation state
  const [removeTarget, setRemoveTarget] = useState<{
    id: string;
    name: string;
  } | null>(null);
  const [pendingRemoveId, setPendingRemoveId] = useState<string | null>(null);

  // Restore confirmation state
  const [restoreTarget, setRestoreTarget] =
    useState<CredentialWithSource | null>(null);
  const [pendingRestoreId, setPendingRestoreId] = useState<string | null>(null);

  // Fetch latest device data
  const { data: deviceData } = useQuery({
    queryKey: ["devices", device.id],
    queryFn: () => devicesApi.get(device.id),
    enabled: open,
    refetchOnMount: "always",
  });

  const currentDevice = deviceData || device;

  // Fetch all credentials
  const { data: credentialsData, isLoading: isLoadingCredentials } = useQuery({
    queryKey: ["credentials", { page: 1, page_size: 100 }],
    queryFn: () => credentialsApi.list({ page: 1, page_size: 100 }),
    enabled: open,
  });

  const invalidateDeviceQueries = () => {
    queryClient.invalidateQueries({ queryKey: ["devices", device.id] });
    queryClient.invalidateQueries({ queryKey: ["devices"] });
  };

  // Associate credential mutation
  const associateMutation = useMutation({
    mutationFn: (credentialId: string) =>
      devicesApi.associateCredential(device.id, credentialId),
    onSuccess: () => {
      invalidateDeviceQueries();
      toast.success("Credential associated");
      setSelectedCredentialId("");
    },
    onError: (error: unknown) => {
      showErrorToast(error, "Failed to associate credential");
    },
  });

  // Remove credential mutation
  const removeMutation = useMutation({
    mutationFn: (credentialId: string) =>
      devicesApi.removeCredential(device.id, credentialId),
    onSuccess: () => {
      invalidateDeviceQueries();
      toast.success("Credential removed");
      setPendingRemoveId(null);
    },
    onError: (error: unknown) => {
      showErrorToast(error, "Failed to remove credential");
      setPendingRemoveId(null);
    },
  });

  // Override mutation
  const overrideMutation = useMutation({
    mutationFn: ({
      credentialId,
      overrideCredentialId: overrideCId,
      reason,
    }: {
      credentialId: string;
      overrideCredentialId: string;
      reason?: string;
    }) =>
      devicesApi.overrideCredential(
        device.id,
        credentialId,
        overrideCId,
        reason
      ),
    onSuccess: () => {
      invalidateDeviceQueries();
      toast.success("Credential override applied");
      setOverrideTarget(null);
      setOverrideCredentialId("");
      setOverrideReason("");
    },
    onError: (error: unknown) => {
      showErrorToast(error, "Failed to override credential");
    },
  });

  // Exclude mutation
  const excludeMutation = useMutation({
    mutationFn: ({
      credentialId,
      reason,
    }: {
      credentialId: string;
      reason?: string;
    }) => devicesApi.excludeCredential(device.id, credentialId, reason),
    onSuccess: () => {
      invalidateDeviceQueries();
      toast.success("Credential excluded");
      setExcludeTarget(null);
      setExcludeReason("");
    },
    onError: (error: unknown) => {
      showErrorToast(error, "Failed to exclude credential");
    },
  });

  // Restore mutation
  const restoreMutation = useMutation({
    mutationFn: (credentialId: string) =>
      devicesApi.removeExclusion(device.id, credentialId),
    onSuccess: () => {
      invalidateDeviceQueries();
      toast.success("Inherited credential restored");
      setPendingRestoreId(null);
    },
    onError: (error: unknown) => {
      showErrorToast(error, "Failed to restore credential");
      setPendingRestoreId(null);
    },
  });

  const handleAssociate = () => {
    if (!selectedCredentialId) {
      toast.error("Please select a credential");
      return;
    }

    const isAlreadyAssociated = currentDevice.credentials_with_source?.some(
      (cws) => cws.credential.id === selectedCredentialId
    );

    if (isAlreadyAssociated) {
      toast.error("This credential is already associated");
      return;
    }

    associateMutation.mutate(selectedCredentialId);
  };

  const handleRemove = (credentialId: string, credentialName: string) => {
    setRemoveTarget({ id: credentialId, name: credentialName });
  };

  const resetOverrideDialog = () => {
    setOverrideTarget(null);
    setOverrideCredentialId("");
    setOverrideReason("");
  };

  const resetExcludeDialog = () => {
    setExcludeTarget(null);
    setExcludeReason("");
  };

  const handleOverrideConfirm = () => {
    if (!overrideTarget || !overrideCredentialId) return;
    overrideMutation.mutate({
      credentialId: overrideTarget.credential.id,
      overrideCredentialId: overrideCredentialId,
      reason: overrideReason || undefined,
    });
  };

  const handleExcludeConfirm = () => {
    if (!excludeTarget) return;
    excludeMutation.mutate({
      credentialId: excludeTarget.credential.id,
      reason: excludeReason || undefined,
    });
  };

  const handleRestore = (cws: CredentialWithSource) => {
    setRestoreTarget(cws);
  };

  // Filter credentials for selection
  const availableCredentials =
    credentialsData?.data.filter(
      (cred) =>
        !currentDevice.credentials_with_source?.some(
          (cws) => cws.credential.id === cred.id
        )
    ) || [];

  // Categorize credentials
  const directCredentials =
    currentDevice.credentials_with_source?.filter(
      (cws) => cws.source === "direct"
    ) || [];
  const inheritedCredentials =
    currentDevice.credentials_with_source?.filter(
      (cws) => cws.source === "inherited"
    ) || [];
  const excludedCredentials =
    currentDevice.credentials_with_source?.filter(
      (cws) => cws.source === "excluded"
    ) || [];

  const isAnyMutating =
    associateMutation.isPending ||
    removeMutation.isPending ||
    overrideMutation.isPending ||
    excludeMutation.isPending ||
    restoreMutation.isPending;

  return (
    <>
      <Dialog open={open} onOpenChange={onClose}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Manage Credentials</DialogTitle>
            <DialogDescription>
              Associate or remove credentials for device &quot;
              {currentDevice.hostname}
              &quot;. Direct associations take priority over inherited ones. You
              can override or exclude inherited credentials.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-6">
            {/* Direct Credentials */}
            {directCredentials.length > 0 && (
              <div>
                <p className="text-xs font-medium text-muted-foreground mb-2 flex items-center gap-1">
                  <Key className="h-3 w-3" />
                  Direct Association
                </p>
                <div className="space-y-2">
                  {directCredentials.map((cws) => (
                    <div
                      key={cws.credential.id}
                      className="flex items-center justify-between rounded-lg border p-3 bg-background"
                    >
                      <div className="flex-1">
                        <div className="flex items-center gap-2">
                          <p className="font-medium">{cws.credential.name}</p>
                          <Badge variant="default" className="text-xs">
                            Direct
                          </Badge>
                        </div>
                        <p className="text-sm text-muted-foreground">
                          Type: {cws.credential.credential_type}
                          {cws.credential.username &&
                            ` | User: ${cws.credential.username}`}
                        </p>
                      </div>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() =>
                          handleRemove(cws.credential.id, cws.credential.name)
                        }
                        disabled={isAnyMutating}
                      >
                        {pendingRemoveId === cws.credential.id && removeMutation.isPending ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <Trash2 className="h-4 w-4 text-destructive" />
                        )}
                      </Button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Inherited Credentials */}
            {inheritedCredentials.length > 0 && (
              <div>
                <p className="text-xs font-medium text-muted-foreground mb-2">
                  Inherited from Groups
                </p>
                <p className="text-xs text-muted-foreground mb-2 italic">
                  Only one credential per type is inherited. You can override
                  (replace) or exclude (skip) inherited credentials.
                </p>
                <div className="space-y-2">
                  {inheritedCredentials.map((cws) => (
                    <div
                      key={cws.credential.id}
                      className="flex items-center justify-between rounded-lg border p-3 bg-muted/30"
                    >
                      <div className="flex-1">
                        <div className="flex items-center gap-2">
                          <p className="font-medium">{cws.credential.name}</p>
                          <Badge variant="secondary" className="text-xs">
                            Inherited
                          </Badge>
                        </div>
                        <p className="text-sm text-muted-foreground">
                          Type: {cws.credential.credential_type}
                          {cws.credential.username &&
                            ` | User: ${cws.credential.username}`}
                        </p>
                        <p className="text-xs text-muted-foreground mt-1">
                          From group: {cws.source_group_name}
                        </p>
                      </div>
                      <div className="flex gap-1">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setOverrideTarget(cws)}
                          disabled={isAnyMutating}
                          title="Override with a different credential"
                        >
                          <ArrowRightLeft className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setExcludeTarget(cws)}
                          disabled={isAnyMutating}
                          title="Exclude this credential"
                        >
                          <ShieldOff className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Excluded Credentials */}
            {excludedCredentials.length > 0 && (
              <div>
                <p className="text-xs font-medium text-muted-foreground mb-2">
                  Excluded Credentials
                </p>
                <div className="space-y-2">
                  {excludedCredentials.map((cws) => (
                    <div
                      key={cws.credential.id}
                      className="flex items-center justify-between rounded-lg border p-3 bg-red-50 dark:bg-red-950/20 border-red-200 dark:border-red-800"
                    >
                      <div className="flex-1">
                        <div className="flex items-center gap-2">
                          <p className="font-medium line-through text-muted-foreground">
                            {cws.credential.name}
                          </p>
                          <Badge
                            variant="outline"
                            className="text-xs border-red-300 text-red-700 dark:text-red-400"
                          >
                            Excluded
                          </Badge>
                        </div>
                        <p className="text-sm text-muted-foreground">
                          Type: {cws.credential.credential_type} | From:{" "}
                          {cws.source_group_name}
                        </p>
                        {cws.override_reason && (
                          <p className="text-xs text-muted-foreground mt-1 italic">
                            Reason: {cws.override_reason}
                          </p>
                        )}
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => handleRestore(cws)}
                        disabled={isAnyMutating}
                        title="Restore inherited credential"
                      >
                        {pendingRestoreId === cws.credential.id && restoreMutation.isPending ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <RefreshCw className="h-3.5 w-3.5" />
                        )}
                      </Button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* No credentials */}
            {!currentDevice.credentials_with_source?.length && (
              <p className="text-sm text-muted-foreground">
                No credentials associated yet
              </p>
            )}

            {/* Add New Credential */}
            <div>
              <h3 className="text-sm font-semibold mb-3 flex items-center gap-2">
                <Plus className="h-4 w-4" />
                Add Credential Association
              </h3>
              <div className="flex gap-2">
                <Select
                  value={selectedCredentialId}
                  onValueChange={setSelectedCredentialId}
                  disabled={
                    isLoadingCredentials || availableCredentials.length === 0
                  }
                >
                  <SelectTrigger className="flex-1">
                    <SelectValue placeholder="Select credential" />
                  </SelectTrigger>
                  <SelectContent>
                    {isLoadingCredentials ? (
                      <SelectItem value="loading" disabled>
                        Loading...
                      </SelectItem>
                    ) : availableCredentials.length === 0 ? (
                      <SelectItem value="none" disabled>
                        No credentials available
                      </SelectItem>
                    ) : (
                      availableCredentials.map((credential) => (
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
                <Button
                  onClick={handleAssociate}
                  disabled={
                    !selectedCredentialId ||
                    isAnyMutating ||
                    availableCredentials.length === 0
                  }
                >
                  {associateMutation.isPending ? (
                    <>
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      Associating...
                    </>
                  ) : (
                    <>
                      <Plus className="mr-2 h-4 w-4" />
                      Associate
                    </>
                  )}
                </Button>
              </div>
              {availableCredentials.length === 0 && !isLoadingCredentials && (
                <p className="text-xs text-muted-foreground mt-2">
                  All credentials are already associated, or no credentials
                  available
                </p>
              )}
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={onClose}>
              Close
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <CredentialConfirmDialog
        open={overrideTarget !== null}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) {
            resetOverrideDialog();
          }
        }}
        title="Override Inherited Credential"
        description={
          <>
            Exclude &quot;{overrideTarget?.credential.name}&quot; (inherited
            from {overrideTarget?.source_group_name}) and assign a replacement
            credential for this device.
          </>
        }
        confirmLabel="Confirm Override"
        pendingLabel="Overriding..."
        onConfirm={handleOverrideConfirm}
        onCancel={resetOverrideDialog}
        confirmDisabled={!overrideCredentialId}
        isPending={overrideMutation.isPending}
      >
        <div>
          <label className="text-sm font-medium">Replacement Credential</label>
          <Select
            value={overrideCredentialId}
            onValueChange={setOverrideCredentialId}
          >
            <SelectTrigger className="mt-1">
              <SelectValue placeholder="Select replacement credential" />
            </SelectTrigger>
            <SelectContent>
              {credentialsData?.data
                .filter((c) => c.id !== overrideTarget?.credential.id)
                .map((credential) => (
                  <SelectItem key={credential.id} value={credential.id}>
                    <div className="flex items-center gap-2">
                      <span>{credential.name}</span>
                      <Badge variant="outline" className="text-xs">
                        {credential.credential_type}
                      </Badge>
                    </div>
                  </SelectItem>
                ))}
            </SelectContent>
          </Select>
        </div>
        <div>
          <label className="text-sm font-medium">Reason (optional)</label>
          <Input
            className="mt-1"
            placeholder="e.g., Device requires local admin credentials"
            value={overrideReason}
            onChange={(e) => setOverrideReason(e.target.value)}
            maxLength={500}
          />
        </div>
      </CredentialConfirmDialog>

      <CredentialConfirmDialog
        open={excludeTarget !== null}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) {
            resetExcludeDialog();
          }
        }}
        title="Exclude Inherited Credential"
        description={
          <>
            Exclude &quot;{excludeTarget?.credential.name}&quot; (inherited from{" "}
            {excludeTarget?.source_group_name}) from being used on this device.
            The credential will remain in the group but won&apos;t be available
            for this device.
          </>
        }
        confirmLabel="Confirm Exclude"
        pendingLabel="Excluding..."
        confirmVariant="destructive"
        onConfirm={handleExcludeConfirm}
        onCancel={resetExcludeDialog}
        isPending={excludeMutation.isPending}
      >
        <div>
          <label className="text-sm font-medium">Reason (optional)</label>
          <Input
            className="mt-1"
            placeholder="e.g., This device uses a different authentication method"
            value={excludeReason}
            onChange={(e) => setExcludeReason(e.target.value)}
            maxLength={500}
          />
        </div>
      </CredentialConfirmDialog>

      <CredentialConfirmDialog
        open={removeTarget !== null}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) {
            setRemoveTarget(null);
          }
        }}
        title="Remove Credential"
        description={
          <>
            Are you sure you want to remove the association with credential
            &quot;{removeTarget?.name}&quot;? This device will no longer use this
            credential for authentication.
          </>
        }
        confirmLabel="Confirm Remove"
        pendingLabel="Removing..."
        confirmVariant="destructive"
        onConfirm={() => {
          if (removeTarget) {
            setPendingRemoveId(removeTarget.id);
            removeMutation.mutate(removeTarget.id);
            setRemoveTarget(null);
          }
        }}
        onCancel={() => setRemoveTarget(null)}
        isPending={removeMutation.isPending}
      />

      <CredentialConfirmDialog
        open={restoreTarget !== null}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) {
            setRestoreTarget(null);
          }
        }}
        title="Restore Inherited Credential"
        description={
          <>
            Restore &quot;{restoreTarget?.credential.name}&quot; (inherited from{" "}
            {restoreTarget?.source_group_name})? This will remove the exclusion
            and allow the credential to be used on this device again.
          </>
        }
        confirmLabel="Confirm Restore"
        pendingLabel="Restoring..."
        onConfirm={() => {
          if (restoreTarget) {
            setPendingRestoreId(restoreTarget.credential.id);
            restoreMutation.mutate(restoreTarget.credential.id);
            setRestoreTarget(null);
          }
        }}
        onCancel={() => setRestoreTarget(null)}
        isPending={restoreMutation.isPending}
      />
    </>
  );
}
