"use client";

import { useState } from "react";
import { DeviceList } from "@/components/devices/DeviceList";
import { DeviceForm } from "@/components/devices/DeviceForm";
import { DeviceImport } from "@/components/devices/DeviceImport";
import { DeviceDetailDialog } from "@/components/devices/DeviceDetailDialog";
import type { Device } from "@/types/device";

export default function DevicesPage() {
  // Dialog states
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [detailDialogOpen, setDetailDialogOpen] = useState(false);
  const [importDialogOpen, setImportDialogOpen] = useState(false);
  const [selectedDevice, setSelectedDevice] = useState<Device | null>(null);

  const handleCreateDevice = () => {
    setSelectedDevice(null);
    setCreateDialogOpen(true);
  };

  const handleEditDevice = (device: Device) => {
    setSelectedDevice(device);
    setEditDialogOpen(true);
  };

  const handleViewDevice = (device: Device) => {
    setSelectedDevice(device);
    setDetailDialogOpen(true);
  };

  const handleImportDevices = () => {
    setImportDialogOpen(true);
  };

  return (
    <div className="container py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Device Management</h1>
        <p className="text-muted-foreground mt-2">
          Manage your network devices
        </p>
      </div>

      <DeviceList
        onCreateDevice={handleCreateDevice}
        onEditDevice={handleEditDevice}
        onViewDevice={handleViewDevice}
        onImportDevices={handleImportDevices}
      />

      {/* Create Device Dialog */}
      <DeviceForm
        open={createDialogOpen}
        onClose={() => setCreateDialogOpen(false)}
      />

      {/* Edit Device Dialog */}
      <DeviceForm
        device={selectedDevice}
        open={editDialogOpen}
        onClose={() => {
          setEditDialogOpen(false);
          setSelectedDevice(null);
        }}
      />

      {/* Import Devices Dialog */}
      <DeviceImport
        open={importDialogOpen}
        onClose={() => setImportDialogOpen(false)}
      />

      {/* Device Detail Dialog */}
      <DeviceDetailDialog
        device={selectedDevice}
        open={detailDialogOpen}
        onClose={() => {
          setDetailDialogOpen(false);
          setSelectedDevice(null);
        }}
      />
    </div>
  );
}
