"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { Building2, ChevronRight, Server, Eye } from "lucide-react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { groupsApi, SiteWithDeviceCount } from "@/lib/api/groups";
import type { Device } from "@/types/device";

interface RegionSiteAccordionProps {
  regionGroupId: string;
}

// Lazy-loaded device list for each site
function SiteDeviceList({ siteGroupId }: { siteGroupId: string }) {
  const router = useRouter();
  const [page] = useState(1);

  const { data, isLoading } = useQuery({
    queryKey: ["site-devices", siteGroupId, page],
    queryFn: () => groupsApi.getDevices(siteGroupId, page, 10),
  });

  if (isLoading) {
    return (
      <div className="space-y-2 pl-4">
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
      </div>
    );
  }

  const devices = data?.data || [];
  const total = data?.pagination?.total || 0;

  if (devices.length === 0) {
    return (
      <div className="pl-4 py-2 text-sm text-muted-foreground">
        No devices in this site
      </div>
    );
  }

  return (
    <div className="pl-4">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-[200px]">Hostname</TableHead>
            <TableHead>IP Address</TableHead>
            <TableHead>Vendor</TableHead>
            <TableHead>Status</TableHead>
            <TableHead className="w-[80px]">Actions</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {devices.map((device: Device) => (
            <TableRow key={device.id}>
              <TableCell className="font-medium">
                <div className="flex items-center gap-2">
                  <Server className="h-4 w-4 text-muted-foreground" />
                  {device.hostname}
                </div>
              </TableCell>
              <TableCell className="font-mono text-sm">
                {device.ip_address}
              </TableCell>
              <TableCell>{device.vendor || "-"}</TableCell>
              <TableCell>
                <Badge variant={device.is_active ? "default" : "secondary"}>
                  {device.is_active ? "Active" : "Inactive"}
                </Badge>
              </TableCell>
              <TableCell>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => router.push(`/devices/${device.id}`)}
                >
                  <Eye className="h-4 w-4" />
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {total > 10 && (
        <div className="mt-2 text-sm text-muted-foreground">
          Showing 10 of {total} devices.{" "}
          <Button
            variant="link"
            className="p-0 h-auto"
            onClick={() => router.push(`/groups/${siteGroupId}`)}
          >
            View all
          </Button>
        </div>
      )}
    </div>
  );
}

export function RegionSiteAccordion({ regionGroupId }: RegionSiteAccordionProps) {
  const router = useRouter();
  const [expandedSites, setExpandedSites] = useState<string[]>([]);

  const { data, isLoading, error } = useQuery({
    queryKey: ["region-sites", regionGroupId],
    queryFn: () => groupsApi.getRegionSites(regionGroupId),
  });

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="text-destructive">
        Failed to load sites: {error.message}
      </div>
    );
  }

  const sites = data?.sites || [];

  if (sites.length === 0) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        No sites found in this region
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Summary */}
      <div className="flex items-center gap-4 text-sm text-muted-foreground">
        <span>{data?.total_sites} sites</span>
        <span>{data?.total_devices} devices</span>
      </div>

      {/* Sites List */}
      <div className="border rounded-lg divide-y">
        {sites.map((site: SiteWithDeviceCount) => (
          <div key={site.id} className="group">
            {/* Site Header */}
            <div className="flex items-center px-4 py-3 hover:bg-muted/50">
              <button
                type="button"
                className="flex items-center gap-3 flex-1 text-left"
                onClick={() => {
                  if (expandedSites.includes(site.id)) {
                    setExpandedSites(expandedSites.filter(id => id !== site.id));
                  } else {
                    setExpandedSites([...expandedSites, site.id]);
                  }
                }}
              >
                <ChevronRight
                  className={`h-4 w-4 transition-transform ${
                    expandedSites.includes(site.id) ? "rotate-90" : ""
                  }`}
                />
                <Building2 className="h-4 w-4 text-green-600" />
                <span className="font-medium">{site.name}</span>
                <Badge variant="secondary" className="ml-2">
                  {site.device_count} devices
                </Badge>
              </button>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => router.push(`/groups/${site.id}`)}
              >
                View Site
              </Button>
            </div>
            {/* Expanded Content */}
            {expandedSites.includes(site.id) && (
              <div className="px-4 pb-4 pt-2 bg-muted/30">
                <SiteDeviceList siteGroupId={site.id} />
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
