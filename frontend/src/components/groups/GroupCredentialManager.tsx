"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, Key } from "lucide-react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { toast } from "sonner";
import { groupsApi } from "@/lib/api/groups";
import { credentialsApi } from "@/lib/api/credentials";
import type { Credential } from "@/types/device";

interface GroupCredentialManagerProps {
  groupId: string;
}

export function GroupCredentialManager({
  groupId,
}: GroupCredentialManagerProps) {
  const queryClient = useQueryClient();
  const [selectedCredentialId, setSelectedCredentialId] = useState<string>("");

  // Fetch group credentials
  const { data: groupCredentials, isLoading: isLoadingGroupCredentials } =
    useQuery({
      queryKey: ["group-credentials", groupId],
      queryFn: () => groupsApi.getCredentials(groupId),
    });

  // Fetch all credentials
  const { data: allCredentialsData } = useQuery({
    queryKey: ["credentials"],
    queryFn: () => credentialsApi.list({ page: 1, page_size: 100 }),
  });

  // Associate credential mutation
  const associateMutation = useMutation({
    mutationFn: (credentialId: string) =>
      groupsApi.associateCredential(groupId, credentialId),
    onSuccess: () => {
      toast.success("Credential successfully associated with group");
      queryClient.invalidateQueries({
        queryKey: ["group-credentials", groupId],
      });
      setSelectedCredentialId("");
    },
    onError: (error: Error) => {
      toast.error(`Failed to associate: ${error.message}`);
    },
  });

  // Remove credential mutation
  const removeMutation = useMutation({
    mutationFn: (credentialId: string) =>
      groupsApi.removeCredential(groupId, credentialId),
    onSuccess: () => {
      toast.success("Credential removed from group");
      queryClient.invalidateQueries({
        queryKey: ["group-credentials", groupId],
      });
    },
    onError: (error: Error) => {
      toast.error(`Failed to remove: ${error.message}`);
    },
  });

  const handleAssociate = () => {
    if (!selectedCredentialId) {
      toast.error("Please select a credential");
      return;
    }
    associateMutation.mutate(selectedCredentialId);
  };

  const handleRemove = (credentialId: string) => {
    if (confirm("Are you sure you want to remove this credential?")) {
      removeMutation.mutate(credentialId);
    }
  };

  // Filter out already associated credentials
  const availableCredentials =
    allCredentialsData?.data.filter(
      (cred: Credential) =>
        !groupCredentials?.some((gc: Credential) => gc.id === cred.id)
    ) || [];

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Key className="h-5 w-5" />
          Group Credentials
        </CardTitle>
        <CardDescription>
          Manage credentials for this group. Devices in the group without their
          own credentials will use these credentials. Note: Each device will
          only inherit one credential per type. If you add multiple credentials
          of the same type, only the first one will be used.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Add Credential */}
        <div className="flex items-center gap-2">
          <Select
            value={selectedCredentialId}
            onValueChange={setSelectedCredentialId}
          >
            <SelectTrigger className="flex-1">
              <SelectValue placeholder="Select credential..." />
            </SelectTrigger>
            <SelectContent>
              {availableCredentials.length === 0 ? (
                <div className="p-2 text-sm text-muted-foreground">
                  No credentials available
                </div>
              ) : (
                availableCredentials.map((cred: Credential) => (
                  <SelectItem key={cred.id} value={cred.id}>
                    {cred.name} ({cred.credential_type})
                  </SelectItem>
                ))
              )}
            </SelectContent>
          </Select>
          <Button
            onClick={handleAssociate}
            disabled={
              !selectedCredentialId ||
              associateMutation.isPending ||
              availableCredentials.length === 0
            }
          >
            <Plus className="mr-2 h-4 w-4" />
            Add
          </Button>
        </div>

        {/* Credentials List */}
        {isLoadingGroupCredentials ? (
          <div className="text-sm text-muted-foreground">Loading...</div>
        ) : groupCredentials && groupCredentials.length > 0 ? (
          <div className="space-y-2">
            {groupCredentials.map((credential: Credential) => (
              <div
                key={credential.id}
                className="flex items-center justify-between p-3 border rounded-lg"
              >
                <div className="flex items-center gap-3">
                  <Key className="h-4 w-4 text-muted-foreground" />
                  <div>
                    <div className="font-medium">{credential.name}</div>
                    <div className="text-sm text-muted-foreground">
                      <Badge variant="outline" className="text-xs">
                        {credential.credential_type}
                      </Badge>
                      {credential.username && (
                        <span className="ml-2">
                          User: {credential.username}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => handleRemove(credential.id)}
                  disabled={removeMutation.isPending}
                >
                  <Trash2 className="h-4 w-4 text-destructive" />
                </Button>
              </div>
            ))}
          </div>
        ) : (
          <div className="text-center py-8 text-muted-foreground">
            <Key className="h-12 w-12 mx-auto mb-2 opacity-20" />
            <p>No credentials associated with this group yet</p>
            <p className="text-sm mt-1">
              Add credentials for devices in the group to use
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
