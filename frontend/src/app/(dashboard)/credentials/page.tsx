"use client";

import { useState } from "react";
import { CredentialList } from "@/components/credentials/CredentialList";
import { CredentialForm } from "@/components/credentials/CredentialForm";
import { CredentialDetailDialog } from "@/components/credentials/CredentialDetailDialog";
import type { Credential } from "@/types/credential";

export default function CredentialsPage() {
  // Dialog states
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [detailDialogOpen, setDetailDialogOpen] = useState(false);
  const [selectedCredential, setSelectedCredential] =
    useState<Credential | null>(null);

  const handleCreateCredential = () => {
    setSelectedCredential(null);
    setCreateDialogOpen(true);
  };

  const handleEditCredential = (credential: Credential) => {
    setSelectedCredential(credential);
    setEditDialogOpen(true);
  };

  const handleViewCredential = (credential: Credential) => {
    // View details in detail dialog (shows associations)
    setSelectedCredential(credential);
    setDetailDialogOpen(true);
  };

  return (
    <div className="container py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Credential Management</h1>
        <p className="text-muted-foreground mt-2">
          Manage device connection credentials. All sensitive data is encrypted
          and stored securely.
        </p>
      </div>

      <CredentialList
        onCreateCredential={handleCreateCredential}
        onEditCredential={handleEditCredential}
        onViewCredential={handleViewCredential}
      />

      {/* Create Credential Dialog */}
      <CredentialForm
        open={createDialogOpen}
        onClose={() => setCreateDialogOpen(false)}
      />

      {/* Edit Credential Dialog */}
      <CredentialForm
        credential={selectedCredential}
        open={editDialogOpen}
        onClose={() => {
          setEditDialogOpen(false);
          setSelectedCredential(null);
        }}
      />

      {/* Credential Detail Dialog (shows associations) */}
      <CredentialDetailDialog
        credential={selectedCredential}
        open={detailDialogOpen}
        onClose={() => {
          setDetailDialogOpen(false);
          setSelectedCredential(null);
        }}
      />
    </div>
  );
}
