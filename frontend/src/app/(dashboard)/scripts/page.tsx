"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Plus, Upload } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { DeleteConfirmationDialog } from "@/components/common/DeleteConfirmationDialog";
import { ScriptFilters } from "@/components/scripts/ScriptFilters";
import { ScriptList } from "@/components/scripts/ScriptList";
import { ScriptUploadDialog } from "@/components/scripts/ScriptUploadDialog";
import { scriptsApi } from "@/lib/api/scripts";
import { useAuth } from "@/hooks/useAuth";
import { usePermissions } from "@/hooks/usePermissions";
import { Script } from "@/types/script";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";

const STORAGE_KEY = "netorch-scripts-page-size";

export default function ScriptsPage() {
  const router = useRouter();
  const { user } = useAuth();
  const { can } = usePermissions();
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [isDeleting, setIsDeleting] = useState(false);

  // Filters
  const [search, setSearch] = useState("");
  const [type, setType] = useState("all");

  // Pagination
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(() => getStoredPageSize(STORAGE_KEY));

  // Dialogs
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [isBatchDeleteOpen, setIsBatchDeleteOpen] = useState(false);

  // Fetch scripts using useQuery
  const { data: scriptsData, isLoading, refetch } = useQuery({
    queryKey: ["scripts", page, pageSize, search, type, user?.id],
    queryFn: () =>
      scriptsApi.list({
        page,
        page_size: pageSize,
        search: search || undefined,
        ...(type !== "all" && { script_type: type }),
      }),
    refetchOnWindowFocus: true,
    staleTime: 0,
    refetchOnMount: true,
  });

  const handlePageChange = (newPage: number) => {
    setPage(newPage);
    setSelectedIds(new Set());
  };

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setPageSize(newSize);
    setPage(1);
    setSelectedIds(new Set());
  };

  usePageOverflowCorrection(page, scriptsData?.pagination?.total_pages, handlePageChange);

  const handleEdit = (script: Script) => {
    router.push(`/scripts/${script.id}/edit`);
  };

  const handleCreate = () => {
    router.push('/scripts/new');
  };

  const handleDelete = async (script: Script) => {
    try {
      await scriptsApi.delete(script.id);
      toast.success("Script deleted successfully");
      refetch();
    } catch (error) {
      console.error("Failed to delete script:", error);
      toast.error("Failed to delete script");
    }
  };

  const handleRun = (script: Script) => {
    // Navigate to tasks page with create dialog open and script pre-selected
    router.push(`/tasks?create=true&script_id=${script.id}`);
  };

  const handleBulkDelete = () => {
    if (selectedIds.size === 0) return;
    setIsBatchDeleteOpen(true);
  };

  const confirmBulkDelete = async () => {
    try {
      setIsDeleting(true);
      await Promise.all(Array.from(selectedIds).map((id) => scriptsApi.delete(id)));
      toast.success(`Successfully deleted ${selectedIds.size} scripts`);
      setSelectedIds(new Set());
      refetch();
    } catch (error) {
      console.error("Failed to delete scripts:", error);
      toast.error("Failed to delete some scripts");
    } finally {
      setIsDeleting(false);
      setIsBatchDeleteOpen(false);
    }
  };

  return (
    <div className="container py-8">
      <div className="mb-8 flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold">Script Library</h1>
          <p className="text-muted-foreground mt-2">
            Manage and reuse automation scripts and playbooks.
          </p>
        </div>
      </div>

      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <ScriptFilters
            search={search}
            onSearchChange={(v) => { setSearch(v); setPage(1); }}
            type={type}
            onTypeChange={(v) => { setType(v); setPage(1); }}
            selectedCount={selectedIds.size}
            onBulkDelete={handleBulkDelete}
            isDeleting={isDeleting}
          />
          <div className="flex gap-2">
            {can("script", "create") && (
              <Button variant="outline" onClick={() => setIsUploadOpen(true)}>
                <Upload className="mr-2 h-4 w-4" />
                Upload
              </Button>
            )}
            {can("script", "create") && (
              <Button onClick={handleCreate}>
                <Plus className="mr-2 h-4 w-4" />
                Create Script
              </Button>
            )}
          </div>
        </div>

        <ScriptList
          scripts={scriptsData?.data || []}
          isLoading={isLoading}
          onEdit={handleEdit}
          onDelete={handleDelete}
          onRun={handleRun}
          currentUserId={user?.id}
          isAdmin={user?.is_superuser}
          selectedIds={selectedIds}
          onSelectedIdsChange={setSelectedIds}
          pagination={scriptsData?.pagination}
          onPageChange={handlePageChange}
          onPageSizeChange={handlePageSizeChange}
        />
      </div>

      <ScriptUploadDialog
        open={isUploadOpen}
        onOpenChange={setIsUploadOpen}
        onSuccess={() => refetch()}
      />

      <DeleteConfirmationDialog
        open={isBatchDeleteOpen}
        onOpenChange={setIsBatchDeleteOpen}
        onConfirm={confirmBulkDelete}
        title="Confirm Delete Selected Scripts"
        description={
          <>
            Are you sure you want to delete <strong>{selectedIds.size}</strong>{" "}
            selected scripts?
            <br />
            <br />
            This action cannot be undone.
          </>
        }
        isDeleting={isDeleting}
      />
    </div>
  );
}
