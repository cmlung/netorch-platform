"use client";

import { useEffect } from "react";
import {
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { UseFormReturn } from "react-hook-form";
import type { CredentialFormValues } from "./CredentialForm";

interface ServiceMetadataFieldsProps {
  serviceName: string;
  credentialType: string;
  form: UseFormReturn<CredentialFormValues>;
}

export function ServiceMetadataFields({
  serviceName,
  credentialType,
  form,
}: ServiceMetadataFieldsProps) {
  const isCvaas = credentialType === "api_token" && serviceName === "cvaas";
  useEffect(() => {
    if (!isCvaas) {
      form.setValue("cvaas_url", "");
    }
  }, [isCvaas, form]);

  // SolarWinds fields
  if (credentialType === "username_password" && serviceName === "solarwinds") {
    return (
      <>
        <FormField
          control={form.control}
          name="source_id"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Source Key (Source ID)</FormLabel>
              <FormControl>
                <Input placeholder="e.g., na, emea" {...field} />
              </FormControl>
              <FormDescription>
                Unique key for this SolarWinds system. Use a short ID
                like na or emea to keep multi-source data separated.
                If empty, credential name is used.
              </FormDescription>
              <FormMessage />
            </FormItem>
          )}
        />
        <FormField
          control={form.control}
          name="host"
          render={({ field }) => (
            <FormItem>
              <FormLabel>SolarWinds Host *</FormLabel>
              <FormControl>
                <Input placeholder="e.g., solarwinds.company.local" {...field} />
              </FormControl>
              <FormDescription>
                Hostname or IP of SolarWinds SWIS endpoint.
              </FormDescription>
              <FormMessage />
            </FormItem>
          )}
        />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <FormField
            control={form.control}
            name="port"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Port</FormLabel>
                <FormControl>
                  <Input placeholder="17774" {...field} />
                </FormControl>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="verify_ssl"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Verify SSL</FormLabel>
                <Select
                  onValueChange={field.onChange}
                  value={field.value || "false"}
                >
                  <FormControl>
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    <SelectItem value="true">true</SelectItem>
                    <SelectItem value="false">false</SelectItem>
                  </SelectContent>
                </Select>
                <FormMessage />
              </FormItem>
            )}
          />
        </div>
        <FormField
          control={form.control}
          name="swis_path"
          render={({ field }) => (
            <FormItem>
              <FormLabel>SWIS Path</FormLabel>
              <FormControl>
                <Input placeholder="/SolarWinds/InformationService/v3/Json" {...field} />
              </FormControl>
              <FormMessage />
            </FormItem>
          )}
        />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <FormField
            control={form.control}
            name="status_up"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Device Status Value (Up)</FormLabel>
                <FormControl>
                  <Input placeholder="1" {...field} />
                </FormControl>
                <FormDescription>
                  Sync only nodes with this SolarWinds status value.
                  Most environments use 1 for Up.
                </FormDescription>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="vendor_filters"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Vendor Filters</FormLabel>
                <FormControl>
                  <Input placeholder="Cisco, Arista Networks" {...field} />
                </FormControl>
                <FormDescription>
                  逗號分隔多個 vendor 名稱，需與 SolarWinds Vendor 欄位完全一致。
                </FormDescription>
                <FormMessage />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="active"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Enable This Source</FormLabel>
                <Select
                  onValueChange={field.onChange}
                  value={field.value || "true"}
                >
                  <FormControl>
                    <SelectTrigger>
                      <SelectValue />
                    </SelectTrigger>
                  </FormControl>
                  <SelectContent>
                    <SelectItem value="true">true</SelectItem>
                    <SelectItem value="false">false</SelectItem>
                  </SelectContent>
                </Select>
                <FormDescription>
                  If false, this source stays saved but is excluded from
                  sync runs.
                </FormDescription>
                <FormMessage />
              </FormItem>
            )}
          />
        </div>
        <FormField
          control={form.control}
          name="exclude_descriptions"
          render={({ field }) => (
            <FormItem>
              <FormLabel>Exclude Descriptions</FormLabel>
              <FormControl>
                <Input placeholder="NX-OS, Nexus" {...field} />
              </FormControl>
              <FormDescription>
                Comma-separated patterns to exclude by SNMP sysDescr.
                Use &quot;NX-OS, Nexus&quot; to exclude all NX-OS devices.
              </FormDescription>
              <FormMessage />
            </FormItem>
          )}
        />
      </>
    );
  }

  // CVaaS fields
  if (credentialType === "api_token" && serviceName === "cvaas") {
    return (
      <FormField
        control={form.control}
        name="cvaas_url"
        render={({ field }) => (
          <FormItem>
            <FormLabel>CVaaS URL *</FormLabel>
            <FormControl>
              <Input placeholder="https://www.arista.io" {...field} />
            </FormControl>
            <FormDescription>
              CloudVision-as-a-Service URL (e.g., https://www.arista.io
              or https://www.cv-staging.corp.arista.io)
            </FormDescription>
            <FormMessage />
          </FormItem>
        )}
      />
    );
  }

  return null;
}
