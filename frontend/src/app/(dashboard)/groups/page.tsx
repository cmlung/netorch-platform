"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { GroupList } from "@/components/groups/GroupList";
import { GroupFormDialog } from "@/components/groups/GroupFormDialog";
import { groupsApi } from "@/lib/api/groups";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Globe, Building2, FolderOpen, Layers } from "lucide-react";
import type { GroupType } from "@/types/group";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";

const STORAGE_KEY = "netorch-groups-page-size";

export default function GroupsPage() {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(() => getStoredPageSize(STORAGE_KEY));
  const [isCreateDialogOpen, setIsCreateDialogOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [activeTab, setActiveTab] = useState<"all" | GroupType>("all");

  // Fetch group type counts
  const { data: countsData } = useQuery({
    queryKey: ["group-type-counts"],
    queryFn: () => groupsApi.getTypeCounts(),
    staleTime: 30000,
    refetchOnWindowFocus: true,
  });

  const counts = countsData || { region: 0, site: 0, manual: 0, total: 0 };

  // Fetch groups with filter
  const {
    data: groupsData,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["groups", page, pageSize, search, activeTab],
    queryFn: () =>
      groupsApi.list({
        page,
        page_size: pageSize,
        search: search || undefined,
        group_type: activeTab === "all" ? undefined : activeTab,
      }),
    refetchInterval: 5000,
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const handleTabChange = (value: string) => {
    setActiveTab(value as "all" | GroupType);
    setPage(1); // Reset to first page when switching tabs
  };

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setPageSize(newSize);
    setPage(1);
  };

  usePageOverflowCorrection(page, groupsData?.total_pages, setPage);

  const handleRefresh = () => {
    refetch();
  };

  return (
    <div className="container py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Device Groups</h1>
        <p className="text-muted-foreground mt-2">
          Manage device groups for batch operations on multiple devices
        </p>
      </div>

      <Tabs value={activeTab} onValueChange={handleTabChange} className="space-y-4">
        <TabsList className="grid w-full grid-cols-4 lg:w-[600px]">
          <TabsTrigger value="all" className="flex items-center gap-2">
            <Layers className="h-4 w-4" />
            <span>All</span>
            <span className="ml-1 text-xs text-muted-foreground">
              ({counts.total})
            </span>
          </TabsTrigger>
          <TabsTrigger value="region" className="flex items-center gap-2">
            <Globe className="h-4 w-4" />
            <span>Region</span>
            <span className="ml-1 text-xs text-muted-foreground">
              ({counts.region})
            </span>
          </TabsTrigger>
          <TabsTrigger value="site" className="flex items-center gap-2">
            <Building2 className="h-4 w-4" />
            <span>Site</span>
            <span className="ml-1 text-xs text-muted-foreground">
              ({counts.site})
            </span>
          </TabsTrigger>
          <TabsTrigger value="manual" className="flex items-center gap-2">
            <FolderOpen className="h-4 w-4" />
            <span>Manual</span>
            <span className="ml-1 text-xs text-muted-foreground">
              ({counts.manual})
            </span>
          </TabsTrigger>
        </TabsList>

        <TabsContent value={activeTab} className="mt-4">
          <GroupList
            groups={groupsData?.groups || []}
            total={groupsData?.total || 0}
            page={page}
            pageSize={pageSize}
            totalPages={groupsData?.total_pages || 0}
            isLoading={isLoading}
            error={error as Error}
            search={search}
            activeTab={activeTab}
            onSearch={(value) => {
              setSearch(value);
              setPage(1);
            }}
            onPageChange={setPage}
            onPageSizeChange={handlePageSizeChange}
            onRefresh={handleRefresh}
            onCreateGroup={() => setIsCreateDialogOpen(true)}
          />
        </TabsContent>
      </Tabs>

      {/* Create Dialog */}
      <GroupFormDialog
        open={isCreateDialogOpen}
        onOpenChange={setIsCreateDialogOpen}
        onSuccess={() => {
          setIsCreateDialogOpen(false);
          refetch();
        }}
      />
    </div>
  );
}
