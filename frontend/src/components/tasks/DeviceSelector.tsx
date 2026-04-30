"use client";

import * as React from "react";
import { Check, ChevronsUpDown, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Badge } from "@/components/ui/badge";
import { useQuery } from "@tanstack/react-query";
import { devicesApi } from "@/lib/api/devices";
import type { Device } from "@/types/device";

// Common interface for display purposes
export interface DisplayDevice {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
}

interface DeviceSelectorProps {
  selectedDeviceIds: string[];
  selectedDeviceObjects?: DisplayDevice[];
  onSelect: (deviceIds: string[], selectedObjects: DisplayDevice[]) => void;
}

export function DeviceSelector({
  selectedDeviceIds,
  selectedDeviceObjects = [],
  onSelect,
}: DeviceSelectorProps) {
  const [open, setOpen] = React.useState(false);
  const [search, setSearch] = React.useState("");

  // Fetch devices with search
  const { data } = useQuery({
    queryKey: ["devices", "search", search],
    queryFn: () =>
      devicesApi.list({
        page: 1,
        page_size: 50,
        search: search,
      }),
    // Keep previous data while fetching new search results
    placeholderData: (previousData) => previousData,
  });

  const devices = data?.data || [];

  const handleSelect = (device: Device) => {
    if (selectedDeviceIds.includes(device.id)) {
      onSelect(
        selectedDeviceIds.filter((id) => id !== device.id),
        selectedDeviceObjects.filter((d) => d.id !== device.id)
      );
    } else {
      onSelect(
        [...selectedDeviceIds, device.id],
        [...selectedDeviceObjects, device]
      );
    }
  };

  const handleRemove = (deviceId: string) => {
    onSelect(
      selectedDeviceIds.filter((id) => id !== deviceId),
      selectedDeviceObjects.filter((d) => d.id !== deviceId)
    );
  };

  return (
    <div className="space-y-3">
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            variant="outline"
            role="combobox"
            aria-expanded={open}
            className="w-full justify-between"
          >
            {selectedDeviceIds.length > 0
              ? `${selectedDeviceIds.length} device(s) selected`
              : "Select devices..."}
            <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-[400px] p-0" align="start">
          <Command shouldFilter={false}>
            <CommandInput 
              placeholder="Search devices..." 
              value={search}
              onValueChange={setSearch}
            />
            <CommandList>
              <CommandEmpty>No devices found.</CommandEmpty>
              <CommandGroup>
                {devices.map((device) => (
                  <CommandItem
                    key={device.id}
                    value={device.id}
                    onSelect={() => handleSelect(device)}
                  >
                    <Check
                      className={cn(
                        "mr-2 h-4 w-4",
                        selectedDeviceIds.includes(device.id)
                          ? "opacity-100"
                          : "opacity-0"
                      )}
                    />
                    <div className="flex flex-col">
                      <span>{device.hostname}</span>
                      <span className="text-xs text-muted-foreground">
                        {device.ip_address} • {device.device_type}
                      </span>
                    </div>
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>

      {/* Selected Devices Badges */}
      {selectedDeviceIds.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {selectedDeviceIds.map((id) => {
            // Find device in selected objects or fallback
            const device = selectedDeviceObjects.find((d) => d.id === id);
            const label = device ? device.hostname : id.substring(0, 8);
            
            return (
              <Badge key={id} variant="secondary" className="pl-2 pr-1 py-1">
                {label}
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-4 w-4 ml-1 hover:bg-transparent text-muted-foreground hover:text-foreground"
                  onClick={() => handleRemove(id)}
                >
                  <X className="h-3 w-3" />
                  <span className="sr-only">Remove</span>
                </Button>
              </Badge>
            );
          })}
        </div>
      )}
    </div>
  );
}
