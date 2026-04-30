"use client";

import { use, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ArrowLeft, Edit, Trash2, Plus, Globe, Building2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { GroupFormDialog } from "@/components/groups/GroupFormDialog";
import { DeleteGroupDialog } from "@/components/groups/DeleteGroupDialog";
import { GroupDeviceList } from "@/components/groups/GroupDeviceList";
import { RegionSiteAccordion } from "@/components/groups/RegionSiteAccordion";
import { AddDevicesDialog } from "@/components/groups/AddDevicesDialog";
import { GroupCredentialManager } from "@/components/groups/GroupCredentialManager";
import { groupsApi } from "@/lib/api/groups";
import { formatDate } from "@/lib/utils";
import { usePermissions } from "@/hooks/usePermissions";

interface GroupDetailPageProps {
  params: Promise<{ id: string }>;
}

export default function GroupDetailPage({ params }: GroupDetailPageProps) {
  const resolvedParams = use(params);
  const router = useRouter();
  const { can } = usePermissions();
  const [isEditDialogOpen, setIsEditDialogOpen] = useState(false);
  const [isDeleteDialogOpen, setIsDeleteDialogOpen] = useState(false);
  const [isAddDevicesDialogOpen, setIsAddDevicesDialogOpen] = useState(false);

  // Fetch group details
  const {
    data: group,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["group", resolvedParams.id],
    queryFn: () => groupsApi.get(resolvedParams.id),
  });

  if (isLoading) {
    return (
      <div className="container mx-auto py-6">
        <div className="flex items-center justify-center h-64">
          <div className="text-muted-foreground">Loading...</div>
        </div>
      </div>
    );
  }

  if (error || !group) {
    return (
      <div className="container mx-auto py-6">
        <div className="flex items-center justify-center h-64">
          <div className="text-destructive">
            Failed to load: {error?.message || "Group not found"}
          </div>
        </div>
      </div>
    );
  }

  // Determine group type
  const isRegionGroup = group.variables?.group_type === "region";
  const isSiteGroup = !!group.variables?.site_id && group.variables?.group_type !== "region";

  return (
    <div className="container mx-auto py-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => router.push("/groups")}
          >
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div>
            <div className="flex items-center gap-3">
              <h1 className="text-3xl font-bold">{group.name}</h1>
              {isRegionGroup && (
                <Badge variant="outline" className="bg-blue-500/10 text-blue-600 border-blue-500/30 gap-1">
                  <Globe className="h-3 w-3" />
                  Region
                </Badge>
              )}
              {isSiteGroup && (
                <Badge variant="outline" className="bg-green-500/10 text-green-600 border-green-500/30 gap-1">
                  <Building2 className="h-3 w-3" />
                  Site
                </Badge>
              )}
            </div>
            {group.description && (
              <p className="text-muted-foreground mt-1">{group.description}</p>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {can("group", "update") && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsEditDialogOpen(true)}
            >
              <Edit className="mr-2 h-4 w-4" />
              Edit
            </Button>
          )}
          {can("group", "delete") && (
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setIsDeleteDialogOpen(true)}
            >
              <Trash2 className="mr-2 h-4 w-4" />
              Delete
            </Button>
          )}
        </div>
      </div>

      {/* Group Info Card */}
      <Card>
        <CardHeader>
          <CardTitle>Group Information</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                Group ID
              </div>
              <div className="mt-1 font-mono text-sm">{group.id}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                Created
              </div>
              <div className="mt-1">{formatDate(group.created_at)}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                Updated
              </div>
              <div className="mt-1">{formatDate(group.updated_at)}</div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Group Variables */}
      <Card>
        <CardHeader>
          <CardTitle>Group Variables</CardTitle>
        </CardHeader>
        <CardContent>
          {group.variables && Object.keys(group.variables).length > 0 ? (
            <div className="grid gap-2">
              {Object.entries(group.variables).map(([key, value]) => (
                <div
                  key={key}
                  className="flex items-center justify-between p-2 border rounded-md"
                >
                  <div className="font-mono text-sm font-medium">{key}</div>
                  <div className="text-sm text-muted-foreground">{String(value)}</div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-sm text-muted-foreground">
              No variables configured for this group.
            </div>
          )}
        </CardContent>
      </Card>

      {/* Group Credentials */}
      <GroupCredentialManager groupId={resolvedParams.id} />

      {/* Devices/Sites Section */}
      {isRegionGroup ? (
        /* Region Group: Show Sites Accordion */
        <Card>
          <CardHeader>
            <CardTitle>Sites in this Region</CardTitle>
          </CardHeader>
          <CardContent>
            <RegionSiteAccordion regionGroupId={resolvedParams.id} />
          </CardContent>
        </Card>
      ) : (
        /* Site/Manual Group: Show Devices List */
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Devices in Group</CardTitle>
              {!isSiteGroup && can("group", "update") && (
                <Button size="sm" onClick={() => setIsAddDevicesDialogOpen(true)}>
                  <Plus className="mr-2 h-4 w-4" />
                  Add Devices
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent>
            <GroupDeviceList groupId={resolvedParams.id} />
          </CardContent>
        </Card>
      )}

      {/* Edit Dialog */}
      <GroupFormDialog
        open={isEditDialogOpen}
        onOpenChange={setIsEditDialogOpen}
        group={group}
        onSuccess={() => {
          setIsEditDialogOpen(false);
          refetch();
        }}
      />

      {/* Delete Dialog */}
      <DeleteGroupDialog
        open={isDeleteDialogOpen}
        onOpenChange={setIsDeleteDialogOpen}
        group={group}
        onSuccess={() => {
          setIsDeleteDialogOpen(false);
          router.push("/groups");
        }}
      />

      {/* Add Devices Dialog */}
      <AddDevicesDialog
        open={isAddDevicesDialogOpen}
        onOpenChange={setIsAddDevicesDialogOpen}
        groupId={resolvedParams.id}
        onSuccess={() => {
          setIsAddDevicesDialogOpen(false);
          refetch();
        }}
      />
    </div>
  );
}
