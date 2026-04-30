"use client";

import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { devicesApi } from "@/lib/api/devices";
import type { Device, CreateDeviceRequest } from "@/types/device";
import { DEVICE_TYPES, VENDORS } from "@/types/device";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";

// Form validation schema
const deviceFormSchema = z.object({
  hostname: z
    .string()
    .min(1, "Hostname is required")
    .max(255, "Hostname cannot exceed 255 characters"),
  ip_address: z
    .string()
    .min(1, "IP address or hostname is required")
    .max(255, "Cannot exceed 255 characters")
    .refine((value) => {
      // IPv4 pattern
      const ipv4Pattern =
        /^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$/;
      // IPv6 pattern (simplified)
      const ipv6Pattern =
        /^(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}$|^::(?:[0-9a-fA-F]{1,4}:){0,6}[0-9a-fA-F]{1,4}$|^[0-9a-fA-F]{1,4}::(?:[0-9a-fA-F]{1,4}:){0,5}[0-9a-fA-F]{1,4}$/;
      // Hostname/FQDN pattern
      const hostnamePattern =
        /^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)*[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$/;

      return (
        ipv4Pattern.test(value) ||
        ipv6Pattern.test(value) ||
        hostnamePattern.test(value)
      );
    }, "Please enter a valid IP address (IPv4/IPv6) or hostname (FQDN)"),
  device_type: z.string().min(1, "Device type is required"),
  vendor: z.string().min(1, "Vendor is required"),
  location: z.string().optional(),
  tags: z.string().optional(),
  is_active: z.boolean().default(true),
});

type DeviceFormValues = z.infer<typeof deviceFormSchema>;

interface DeviceFormProps {
  device?: Device | null;
  open: boolean;
  onClose: () => void;
}

export function DeviceForm({ device, open, onClose }: DeviceFormProps) {
  const queryClient = useQueryClient();
  const isEdit = !!device;

  const form = useForm<DeviceFormValues>({
    resolver: zodResolver(deviceFormSchema),
    defaultValues: {
      hostname: "",
      ip_address: "",
      device_type: "",
      vendor: "",
      location: "",
      tags: "",
      is_active: true,
    },
  });

  // Reset form when device changes
  useEffect(() => {
    if (device) {
      form.reset({
        hostname: device.hostname,
        ip_address: device.ip_address,
        device_type: device.device_type,
        vendor: device.vendor,
        location: device.location || "",
        tags: device.tags
          ? Object.entries(device.tags)
              .map(([key, value]) => `${key}=${value}`)
              .join(", ")
          : "",
        is_active: device.is_active,
      });
    } else {
      form.reset({
        hostname: "",
        ip_address: "",
        device_type: "",
        vendor: "",
        location: "",
        tags: "",
        is_active: true,
      });
    }
  }, [device, form]);

  // Create mutation
  const createMutation = useMutation({
    mutationFn: devicesApi.create,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["devices"] });
      toast.success("Device created");
      onClose();
      form.reset();
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to create device");
    },
  });

  // Update mutation
  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: any }) =>
      devicesApi.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["devices"] });
      toast.success("Device updated");
      onClose();
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to update device");
    },
  });

  const onSubmit = (values: DeviceFormValues) => {
    // Parse tags
    // Parse tags
    const tags: Record<string, string> = {};
    if (values.tags) {
      values.tags.split(",").forEach((tag) => {
        const [key, value] = tag.split("=").map((s) => s.trim());
        if (key && value) {
          tags[key] = value;
        } else if (key) {
          // Handle case where only key is provided (e.g. "production") -> "production": "true" or similar?
          // Or just ignore? For now let's assume key=value is required, or treat single word as key=true
          tags[key] = "true";
        }
      });
    }

    const data: CreateDeviceRequest = {
      hostname: values.hostname,
      ip_address: values.ip_address,
      device_type: values.device_type,
      vendor: values.vendor,
      location: values.location || undefined,
      tags: Object.keys(tags).length > 0 ? tags : undefined,
      is_active: values.is_active,
    };

    if (isEdit && device) {
      updateMutation.mutate({ id: device.id, data });
    } else {
      createMutation.mutate(data);
    }
  };

  const isLoading = createMutation.isPending || updateMutation.isPending;

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{isEdit ? "Edit Device" : "Add Device"}</DialogTitle>
          <DialogDescription>
            {isEdit
              ? "Update device information. All fields are required."
              : "Create a new network device. Please fill in all necessary information."}
          </DialogDescription>
        </DialogHeader>

        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
            {/* Hostname */}
            <FormField
              control={form.control}
              name="hostname"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Hostname *</FormLabel>
                  <FormControl>
                    <Input placeholder="e.g., switch-01" {...field} />
                  </FormControl>
                  <FormDescription>
                    Device hostname or identifier
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            {/* IP Address */}
            <FormField
              control={form.control}
              name="ip_address"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>IP Address or Hostname *</FormLabel>
                  <FormControl>
                    <Input
                      placeholder="e.g., 192.168.1.1 or switch01.example.com"
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Device IP address (IPv4/IPv6) or fully qualified domain name
                    (FQDN)
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            {/* Device Type and Vendor in a row */}
            <div className="grid grid-cols-2 gap-4">
              {/* Device Type */}
              <FormField
                control={form.control}
                name="device_type"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Device Type *</FormLabel>
                    <Select
                      onValueChange={field.onChange}
                      defaultValue={field.value}
                      value={field.value}
                    >
                      <FormControl>
                        <SelectTrigger>
                          <SelectValue placeholder="Select device type" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {DEVICE_TYPES.map((type) => (
                          <SelectItem key={type.value} value={type.value}>
                            {type.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />

              {/* Vendor */}
              <FormField
                control={form.control}
                name="vendor"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Vendor *</FormLabel>
                    <Select
                      onValueChange={field.onChange}
                      defaultValue={field.value}
                      value={field.value}
                    >
                      <FormControl>
                        <SelectTrigger>
                          <SelectValue placeholder="Select vendor" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {VENDORS.map((vendor) => (
                          <SelectItem key={vendor.value} value={vendor.value}>
                            {vendor.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>

            {/* Location */}
            <FormField
              control={form.control}
              name="location"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Location</FormLabel>
                  <FormControl>
                    <Input placeholder="e.g., Data Center A" {...field} />
                  </FormControl>
                  <FormDescription>
                    Physical location of the device
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            {/* Tags */}
            <FormField
              control={form.control}
              name="tags"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Tags</FormLabel>
                  <FormControl>
                    <Input
                      placeholder="e.g., env=production, type=core"
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Separate multiple tags with commas in &quot;key=value&quot; format (e.g., env=prod, site=ny)
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            {/* Is Active */}
            <FormField
              control={form.control}
              name="is_active"
              render={({ field }) => (
                <FormItem className="flex flex-row items-center justify-between rounded-lg border p-4">
                  <div className="space-y-0.5">
                    <FormLabel className="text-base">Active Status</FormLabel>
                    <FormDescription>
                      Inactive devices cannot execute tasks
                    </FormDescription>
                  </div>
                  <FormControl>
                    <Switch
                      checked={field.value}
                      onCheckedChange={field.onChange}
                    />
                  </FormControl>
                </FormItem>
              )}
            />

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={onClose}
                disabled={isLoading}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={isLoading}>
                {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                {isEdit ? "Update" : "Create"}
              </Button>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
