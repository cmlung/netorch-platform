"use client";

import { use } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { ArrowLeft, Edit } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { devicesApi } from "@/lib/api/devices";
import { formatDate } from "@/lib/utils";
import { usePermissions } from "@/hooks/usePermissions";

interface DeviceDetailPageProps {
  params: Promise<{ id: string }>;
}

export default function DeviceDetailPage({ params }: DeviceDetailPageProps) {
  const resolvedParams = use(params);
  const router = useRouter();
  const { can } = usePermissions();

  // Fetch device details
  const {
    data: device,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["device", resolvedParams.id],
    queryFn: () => devicesApi.get(resolvedParams.id),
  });

  if (isLoading) {
    return (
      <div className="container mx-auto py-6">
        <div className="flex items-center justify-center h-64">
          <div className="text-muted-foreground">載入中...</div>
        </div>
      </div>
    );
  }

  if (error || !device) {
    return (
      <div className="container mx-auto py-6">
        <div className="flex items-center justify-center h-64">
          <div className="text-destructive">
            載入失敗: {error?.message || "Device not found"}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto py-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Button
            variant="ghost"
            size="icon"
            onClick={() => router.push("/devices")}
          >
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div>
            <h1 className="text-3xl font-bold">{device.hostname}</h1>
            <p className="text-muted-foreground mt-1">{device.ip_address}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={device.is_active ? "default" : "secondary"}>
            {device.is_active ? "Active" : "Inactive"}
          </Badge>
          {can("device", "update") && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => router.push(`/devices?edit=${device.id}`)}
            >
              <Edit className="mr-2 h-4 w-4" />
              編輯
            </Button>
          )}
        </div>
      </div>

      {/* Device Info Card */}
      <Card>
        <CardHeader>
          <CardTitle>Device 資訊</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                Device ID
              </div>
              <div className="mt-1 font-mono text-sm">{device.id}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                Hostname
              </div>
              <div className="mt-1">{device.hostname}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                IP Address
              </div>
              <div className="mt-1 font-mono">{device.ip_address}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                Device Type
              </div>
              <div className="mt-1">{device.device_type}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                Vendor
              </div>
              <div className="mt-1">{device.vendor}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                Location
              </div>
              <div className="mt-1">
                {device.location || (
                  <span className="text-muted-foreground">-</span>
                )}
              </div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                建立時間
              </div>
              <div className="mt-1">{formatDate(device.created_at)}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-muted-foreground">
                更新時間
              </div>
              <div className="mt-1">{formatDate(device.updated_at)}</div>
            </div>
          </div>

          {/* Tags */}
          {device.tags && Object.keys(device.tags).length > 0 && (
            <div>
              <div className="text-sm font-medium text-muted-foreground mb-2">
                Tags
              </div>
              <div className="flex flex-wrap gap-2">
                {Object.entries(device.tags).map(([key, value]) => (
                  <Badge key={key} variant="outline">
                    {key}: {value}
                  </Badge>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Credentials Card */}
      {device.credentials && device.credentials.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>關聯的 Credentials</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {device.credentials.map((credential) => (
                <div
                  key={credential.id}
                  className="flex items-center justify-between p-3 border rounded-lg"
                >
                  <div>
                    <div className="font-medium">{credential.name}</div>
                    <div className="text-sm text-muted-foreground">
                      {credential.credential_type}
                      {credential.username && ` - ${credential.username}`}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Groups Card */}
      {device.groups && device.groups.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>所屬 Groups</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {device.groups.map((group) => (
                <div
                  key={group.id}
                  className="flex items-center justify-between p-3 border rounded-lg cursor-pointer hover:bg-muted/50"
                  onClick={() => router.push(`/groups/${group.id}`)}
                >
                  <div>
                    <div className="font-medium">{group.name}</div>
                    {group.description && (
                      <div className="text-sm text-muted-foreground">
                        {group.description}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
