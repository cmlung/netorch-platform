"use client";

import { use } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { format } from "date-fns";
import {
  ArrowLeft,
  Calendar,
  CheckCircle,
  Clock,
  Copy,
  Database,
  FileText,
  Hash,
  XCircle,
} from "lucide-react";

import { configsApi } from "@/lib/api/configs";
import { devicesApi } from "@/lib/api/devices";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "sonner";

interface ConfigDetailPageProps {
  params: Promise<{ id: string }>;
}

export default function ConfigDetailPage({ params }: ConfigDetailPageProps) {
  const resolvedParams = use(params);
  const router = useRouter();

  const {
    data: config,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["config", resolvedParams.id],
    queryFn: () => configsApi.get(resolvedParams.id),
  });

  const { data: device } = useQuery({
    queryKey: ["device", config?.device_id],
    queryFn: () => devicesApi.get(config!.device_id),
    enabled: !!config?.device_id,
  });

  const handleCopyContent = () => {
    if (config?.content) {
      navigator.clipboard.writeText(config.content);
      toast.success("Config content copied to clipboard");
    }
  };

  if (isLoading) {
    return (
      <div className="container mx-auto py-6 space-y-6">
        <div className="flex items-center gap-4">
          <Skeleton className="h-10 w-10" />
          <div className="space-y-2">
            <Skeleton className="h-8 w-48" />
            <Skeleton className="h-4 w-32" />
          </div>
        </div>
        <Card>
          <CardHeader>
            <Skeleton className="h-6 w-32" />
          </CardHeader>
          <CardContent>
            <Skeleton className="h-96 w-full" />
          </CardContent>
        </Card>
      </div>
    );
  }

  if (error || !config) {
    return (
      <div className="container mx-auto py-6">
        <div className="flex flex-col items-center justify-center h-64 gap-4">
          <XCircle className="h-12 w-12 text-destructive" />
          <div className="text-destructive text-lg font-medium">
            Config not found
          </div>
          <p className="text-muted-foreground">
            The requested configuration snapshot does not exist or has been
            deleted.
          </p>
          <Button variant="outline" onClick={() => router.back()}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Go Back
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto py-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Button variant="ghost" size="icon" onClick={() => router.back()}>
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div>
            <h1 className="text-2xl font-bold flex items-center gap-2">
              <FileText className="h-6 w-6" />
              Configuration Snapshot
            </h1>
            <p className="text-muted-foreground mt-1 font-mono text-sm">
              {config.id}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Badge
            variant={config.status === "success" ? "default" : "destructive"}
            className="flex items-center gap-1"
          >
            {config.status === "success" ? (
              <CheckCircle className="h-3 w-3" />
            ) : (
              <XCircle className="h-3 w-3" />
            )}
            {config.status}
          </Badge>
        </div>
      </div>

      {/* Metadata Card */}
      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Snapshot Information</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="space-y-1">
              <div className="text-sm text-muted-foreground flex items-center gap-1">
                <Database className="h-3 w-3" />
                Device
              </div>
              <div className="font-medium">
                {device ? (
                  <Button
                    variant="link"
                    className="p-0 h-auto font-medium"
                    onClick={() => router.push(`/devices/${config.device_id}`)}
                  >
                    {device.hostname}
                  </Button>
                ) : (
                  <span className="font-mono text-sm">
                    {config.device_id.slice(0, 8)}...
                  </span>
                )}
              </div>
            </div>
            <div className="space-y-1">
              <div className="text-sm text-muted-foreground flex items-center gap-1">
                <Calendar className="h-3 w-3" />
                Created At
              </div>
              <div className="font-medium">
                {format(new Date(config.created_at), "yyyy-MM-dd HH:mm:ss")}
              </div>
            </div>
            <div className="space-y-1">
              <div className="text-sm text-muted-foreground flex items-center gap-1">
                <Hash className="h-3 w-3" />
                Config Hash
              </div>
              <div className="font-mono text-sm truncate" title={config.config_hash}>
                {config.config_hash?.slice(0, 16)}...
              </div>
            </div>
            <div className="space-y-1">
              <div className="text-sm text-muted-foreground flex items-center gap-1">
                <Clock className="h-3 w-3" />
                Status
              </div>
              <div className="font-medium capitalize">{config.status}</div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Config Content Card */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-lg">Configuration Content</CardTitle>
          {config.content && (
            <Button variant="outline" size="sm" onClick={handleCopyContent}>
              <Copy className="mr-2 h-4 w-4" />
              Copy
            </Button>
          )}
        </CardHeader>
        <CardContent>
          {config.content ? (
            <pre className="bg-muted p-4 rounded-lg overflow-auto max-h-[600px] text-sm font-mono whitespace-pre-wrap">
              {config.content}
            </pre>
          ) : config.error_message ? (
            <div className="bg-destructive/10 text-destructive p-4 rounded-lg">
              <div className="font-medium mb-2">Error capturing config:</div>
              <pre className="text-sm whitespace-pre-wrap">
                {config.error_message}
              </pre>
            </div>
          ) : (
            <div className="text-muted-foreground text-center py-8">
              No configuration content available
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
