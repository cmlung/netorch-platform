"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { credentialsApi } from "@/lib/api/credentials";
import type { Credential, CredentialFilters } from "@/types/credential";
import { CREDENTIAL_TYPES } from "@/types/credential";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { toast } from "sonner";
import {
  MoreHorizontal,
  Search,
  Plus,
  Edit,
  Trash2,
  Eye,
  Key,
  Lock,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { DeleteConfirmationDialog } from "@/components/common/DeleteConfirmationDialog";
import { PaginationFooter } from "@/components/ui/pagination-footer";
import { getStoredPageSize, setStoredPageSize } from "@/lib/pagination";
import { usePageOverflowCorrection } from "@/lib/use-page-overflow-correction";
import { usePermissions } from "@/hooks/usePermissions";

const STORAGE_KEY = "netorch-credentials-page-size";

interface CredentialListProps {
  onCreateCredential: () => void;
  onEditCredential: (credential: Credential) => void;
  onViewCredential: (credential: Credential) => void;
}

export function CredentialList({
  onCreateCredential,
  onEditCredential,
  onViewCredential,
}: CredentialListProps) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<CredentialFilters>(() => ({
    page: 1,
    page_size: getStoredPageSize(STORAGE_KEY),
  }));
  const [selectedCredentials, setSelectedCredentials] = useState<Set<string>>(
    new Set()
  );
  const [isDeleting, setIsDeleting] = useState(false);
  const [credentialToDelete, setCredentialToDelete] = useState<Credential | null>(
    null
  );
  const [isBatchDeleteDialogOpen, setIsBatchDeleteDialogOpen] = useState(false);

  // Fetch credentials
  const { data, isLoading, error } = useQuery({
    queryKey: ["credentials", filters],
    queryFn: () => credentialsApi.list(filters),
    refetchInterval: 5000, // Auto-refresh every 5 seconds
    refetchOnWindowFocus: true,
    staleTime: 0, // Ensure data is fetched immediately on mount
    refetchOnMount: true,
  });

  // Delete credential mutation
  const deleteMutation = useMutation({
    mutationFn: credentialsApi.delete,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["credentials"] });
      toast.success("Credential deleted successfully");
      setCredentialToDelete(null);
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to delete credential");
    },
  });

  const handleSearch = (value: string) => {
    setFilters((prev) => ({ ...prev, search: value, page: 1 }));
  };

  const handleTypeFilter = (value: string) => {
    setFilters((prev) => ({
      ...prev,
      credential_type: value === "all" ? undefined : value,
      page: 1,
    }));
  };

  const handleDelete = (credential: Credential) => {
    setCredentialToDelete(credential);
  };

  const confirmDelete = () => {
    if (credentialToDelete) {
      deleteMutation.mutate(credentialToDelete.id);
    }
  };

  const handlePageChange = (newPage: number) => {
    setFilters((prev) => ({ ...prev, page: newPage }));
    setSelectedCredentials(new Set());
  };

  const handlePageSizeChange = (newSize: number) => {
    setStoredPageSize(STORAGE_KEY, newSize);
    setFilters((prev) => ({ ...prev, page_size: newSize, page: 1 }));
    setSelectedCredentials(new Set());
  };

  usePageOverflowCorrection(filters.page, data?.pagination?.total_pages, handlePageChange);

  const handleSelectAll = (checked: boolean) => {
    if (checked && data?.data) {
      setSelectedCredentials(new Set(data.data.map((cred) => cred.id)));
    } else {
      setSelectedCredentials(new Set());
    }
  };

  const handleSelectCredential = (credentialId: string, checked: boolean) => {
    const newSelected = new Set(selectedCredentials);
    if (checked) {
      newSelected.add(credentialId);
    } else {
      newSelected.delete(credentialId);
    }
    setSelectedCredentials(newSelected);
  };

  const handleBatchDelete = async () => {
    if (selectedCredentials.size === 0) {
      toast.error("Please select credentials to delete");
      return;
    }
    setIsBatchDeleteDialogOpen(true);
  };

  const confirmBatchDelete = async () => {

    setIsDeleting(true);
    let successCount = 0;
    let failCount = 0;

    for (const credentialId of selectedCredentials) {
      try {
        await credentialsApi.delete(credentialId);
        successCount++;
      } catch (error) {
        failCount++;
        console.error(`Failed to delete credential ${credentialId}:`, error);
      }
    }

    setIsDeleting(false);
    setSelectedCredentials(new Set());
    setIsBatchDeleteDialogOpen(false);
    queryClient.invalidateQueries({ queryKey: ["credentials"] });

    if (failCount === 0) {
      toast.success(`Successfully deleted ${successCount} credentials`);
    } else {
      toast.warning(
        `Deletion completed: ${successCount} succeeded, ${failCount} failed`
      );
    }
  };

  const getCredentialTypeLabel = (type: string) => {
    return CREDENTIAL_TYPES.find((t) => t.value === type)?.label || type;
  };

  const getMaskedValue = (credential: Credential) => {
    // 根據 credential type 顯示遮罩的值
    if (credential.password_masked) {
      return credential.password_masked;
    }
    if (credential.ssh_key_masked) {
      return credential.ssh_key_masked;
    }
    if (credential.api_token_masked) {
      return credential.api_token_masked;
    }
    return "••••••••";
  };

  if (error) {
    return (
      <div className="rounded-lg border border-destructive bg-destructive/10 p-4">
        <p className="text-sm text-destructive">
          Failed to load credentials list
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="relative w-64">
            <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search credentials..."
              className="pl-8"
              value={filters.search || ""}
              onChange={(e) => handleSearch(e.target.value)}
            />
          </div>

          {/* Type Filter */}
          <Select
            value={filters.credential_type || "all"}
            onValueChange={handleTypeFilter}
          >
            <SelectTrigger className="w-[180px]">
              <SelectValue placeholder="Credential Type" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Types</SelectItem>
              {CREDENTIAL_TYPES.map((type) => (
                <SelectItem key={type.value} value={type.value}>
                  {type.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          {can("credential", "delete") && selectedCredentials.size > 0 && (
            <Button
              variant="destructive"
              size="sm"
              onClick={handleBatchDelete}
              disabled={isDeleting}
            >
              <Trash2 className="mr-2 h-4 w-4" />
              Delete Selected ({selectedCredentials.size})
            </Button>
          )}
        </div>

        {can("credential", "create") && (
          <Button onClick={onCreateCredential}>
            <Plus className="mr-2 h-4 w-4" />
            Create Credential
          </Button>
        )}
      </div>

      {/* Table */}
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              {can("credential", "delete") && (
                <TableHead className="w-12">
                  <Checkbox
                    checked={Boolean(
                      data?.data &&
                      data.data.length > 0 &&
                      selectedCredentials.size === data.data.length
                    )}
                    onCheckedChange={handleSelectAll}
                    aria-label="Select all"
                  />
                </TableHead>
              )}
              <TableHead>Name</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Username</TableHead>
              <TableHead>Credential Value</TableHead>
              <TableHead>Created</TableHead>
              <TableHead>Updated</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center">
                  Loading...
                </TableCell>
              </TableRow>
            ) : !data?.data || data.data.length === 0 ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center">
                  No credentials found
                </TableCell>
              </TableRow>
            ) : (
              data.data.map((credential) => (
                <TableRow
                  key={credential.id}
                  className="cursor-pointer hover:bg-muted/50"
                  onClick={() => onViewCredential(credential)}
                >
                  {can("credential", "delete") && (
                    <TableCell onClick={(e) => e.stopPropagation()}>
                      <Checkbox
                        checked={selectedCredentials.has(credential.id)}
                        onCheckedChange={(checked) =>
                          handleSelectCredential(
                            credential.id,
                            checked as boolean
                          )
                        }
                        aria-label={`Select ${credential.name}`}
                      />
                    </TableCell>
                  )}
                  <TableCell className="font-medium">
                    <div className="flex items-center gap-2">
                      <Key className="h-4 w-4 text-muted-foreground" />
                      {credential.name}
                    </div>
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-col gap-1 items-start">
                      <Badge variant="outline">
                        {getCredentialTypeLabel(credential.credential_type)}
                      </Badge>
                      {!!credential.metadata?.service_name && (
                        <Badge variant="secondary" className="text-xs font-normal">
                          {String(credential.metadata.service_name)}
                        </Badge>
                      )}
                    </div>
                  </TableCell>
                  <TableCell>
                    {credential.username || (
                      <span className="text-sm text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <Lock className="h-3 w-3 text-muted-foreground" />
                      <code className="text-xs text-muted-foreground">
                        {getMaskedValue(credential)}
                      </code>
                    </div>
                  </TableCell>
                  <TableCell>
                    <span className="text-sm text-muted-foreground">
                      {formatDistanceToNow(new Date(credential.created_at), {
                        addSuffix: true,
                      })}
                    </span>
                  </TableCell>
                  <TableCell>
                    <span className="text-sm text-muted-foreground">
                      {formatDistanceToNow(new Date(credential.updated_at), {
                        addSuffix: true,
                      })}
                    </span>
                  </TableCell>
                  <TableCell className="text-right">
                    <DropdownMenu>
                      <DropdownMenuTrigger
                        asChild
                        onClick={(e) => e.stopPropagation()}
                      >
                        <Button variant="ghost" className="h-8 w-8 p-0">
                          <span className="sr-only">Open menu</span>
                          <MoreHorizontal className="h-4 w-4" />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuLabel>Actions</DropdownMenuLabel>
                        <DropdownMenuItem
                          onClick={(e) => {
                            e.stopPropagation();
                            onViewCredential(credential);
                          }}
                        >
                          <Eye className="mr-2 h-4 w-4" />
                          View Details
                        </DropdownMenuItem>
                        {can("credential", "update") && (
                          <DropdownMenuItem
                            onClick={(e) => {
                              e.stopPropagation();
                              onEditCredential(credential);
                            }}
                          >
                            <Edit className="mr-2 h-4 w-4" />
                            Edit
                          </DropdownMenuItem>
                        )}
                        {can("credential", "delete") && (
                          <>
                            <DropdownMenuSeparator />
                            <DropdownMenuItem
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDelete(credential);
                              }}
                              className="text-destructive"
                            >
                              <Trash2 className="mr-2 h-4 w-4" />
                              Delete
                            </DropdownMenuItem>
                          </>
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Pagination */}
      {data?.pagination && (
        <PaginationFooter
          page={data.pagination.page}
          pageSize={data.pagination.page_size}
          total={data.pagination.total}
          totalPages={data.pagination.total_pages}
          onPageChange={handlePageChange}
          onPageSizeChange={handlePageSizeChange}
          noun="credentials"
        />
      )}
      {/* Delete Confirmation Dialog */}
      <DeleteConfirmationDialog
        open={!!credentialToDelete}
        onOpenChange={(open) => !open && setCredentialToDelete(null)}
        onConfirm={confirmDelete}
        title="Confirm Delete Credential"
        description={
          <>
            Are you sure you want to delete credential <strong>&quot;{credentialToDelete?.name}&quot;</strong>?
            <br />
            <br />
            This action cannot be undone.
          </>
        }
        isDeleting={deleteMutation.isPending}
      />

      {/* Batch Delete Confirmation Dialog */}
      <DeleteConfirmationDialog
        open={isBatchDeleteDialogOpen}
        onOpenChange={setIsBatchDeleteDialogOpen}
        onConfirm={confirmBatchDelete}
        title="Confirm Delete Selected Credentials"
        description={
          <>
            Are you sure you want to delete <strong>{selectedCredentials.size}</strong>{" "}
            selected credentials?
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
