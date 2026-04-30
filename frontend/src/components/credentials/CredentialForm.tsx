"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { credentialsApi } from "@/lib/api/credentials";
import type { Credential, CreateCredentialRequest } from "@/types/credential";
import { CREDENTIAL_TYPES } from "@/types/credential";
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
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { toast } from "sonner";
import { Loader2, Eye, EyeOff, Info } from "lucide-react";
import { ServiceMetadataFields } from "./ServiceMetadataFields";

const SERVICE_NAME_OPTIONS = [
  { value: "solarwinds", label: "SolarWinds" },
  { value: "mist", label: "Mist" },
  { value: "meraki", label: "Meraki" },
  { value: "infoblox", label: "Infoblox" },
  { value: "cvaas", label: "Arista CVaaS" },
  { value: "other", label: "Other (Custom)" },
] as const;

const BUILTIN_SERVICE_NAMES: Set<string> = new Set(
  SERVICE_NAME_OPTIONS.filter((item) => item.value !== "other").map(
    (item) => item.value
  )
);

// Form schema
const credentialFormSchema = z.object({
  name: z.string().min(1, "Name is required"),
  credential_type: z.string().min(1, "Type is required"),
  username: z.string().optional(),
  password: z.string().optional(),
  ssh_key: z.string().optional(),
  api_token: z.string().optional(),
  service_name: z.string().optional(),
  description: z.string().optional(),
  source_id: z.string().optional(),
  host: z.string().optional(),
  port: z.string().optional(),
  swis_path: z.string().optional(),
  verify_ssl: z.string().optional(),
  status_up: z.string().optional(),
  vendor_filters: z.string().optional(),
  exclude_descriptions: z.string().optional(),
  active: z.string().optional(),
  cvaas_url: z.string().optional(),
}).superRefine((values, ctx) => {
  const isSolarWinds =
    values.credential_type === "username_password" &&
    values.service_name?.trim().toLowerCase() === "solarwinds";

  if (isSolarWinds && !values.host?.trim()) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ["host"],
      message: "Host is required for SolarWinds source credentials",
    });
  }

  const isCvaas =
    values.credential_type === "api_token" &&
    values.service_name?.trim().toLowerCase() === "cvaas";

  if (isCvaas && !values.cvaas_url?.trim()) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ["cvaas_url"],
      message: "CVaaS URL is required for Arista CVaaS credentials",
    });
  }
});

export type CredentialFormValues = z.infer<typeof credentialFormSchema>;

interface CredentialFormProps {
  credential?: Credential | null;
  open: boolean;
  onClose: () => void;
}

function getVendorFiltersFieldValue(metadata: Record<string, unknown> | undefined): string {
  if (Array.isArray(metadata?.vendor_filters)) {
    const filters = metadata.vendor_filters
      .filter((value): value is string => typeof value === "string")
      .map((value) => value.trim())
      .filter((value) => value.length > 0);
    if (filters.length > 0) {
      return filters.join(", ");
    }
  }

  return "Cisco, Arista Networks";
}

export function CredentialForm({
  credential,
  open,
  onClose,
}: CredentialFormProps) {
  const queryClient = useQueryClient();
  const [showPassword, setShowPassword] = useState(false);
  const [showApiToken, setShowApiToken] = useState(false);
  const [showCvaasUpdateNotice, setShowCvaasUpdateNotice] = useState(false);
  const isEditing = !!credential;

  const form = useForm<CredentialFormValues>({
    resolver: zodResolver(credentialFormSchema),
    defaultValues: {
      name: "",
      credential_type: "ssh_password",
      username: "",
      password: "",
      ssh_key: "",
      api_token: "",
      service_name: "",
      description: "",
      source_id: "",
      host: "",
      port: "17774",
      swis_path: "/SolarWinds/InformationService/v3/Json",
      verify_ssl: "false",
      status_up: "1",
      vendor_filters: "Cisco, Arista Networks",
      exclude_descriptions: "",
      active: "true",
      cvaas_url: "",
    },
  });

  const selectedType = form.watch("credential_type");
  const selectedServiceNameRaw = form.watch("service_name");
  const selectedServiceName = selectedServiceNameRaw?.trim().toLowerCase();
  const serviceSelectValue = !selectedServiceName
    ? "none"
    : BUILTIN_SERVICE_NAMES.has(selectedServiceName)
      ? selectedServiceName
      : "other";

  // Reset form when credential changes
  useEffect(() => {
    if (credential) {
      form.reset({
        name: credential.name,
        credential_type: credential.credential_type,
        username: credential.username || "",
        password: "",
        ssh_key: "",
        api_token: "",
        service_name: (credential.metadata?.service_name as string) || "",
        description: (credential.metadata?.description as string) || "",
        source_id: (credential.metadata?.source_id as string) || "",
        host: (credential.metadata?.host as string) || "",
        port:
          credential.metadata?.port !== undefined
            ? String(credential.metadata?.port)
            : "17774",
        swis_path:
          (credential.metadata?.swis_path as string) ||
          "/SolarWinds/InformationService/v3/Json",
        verify_ssl:
          credential.metadata?.verify_ssl !== undefined
            ? String(Boolean(credential.metadata?.verify_ssl))
            : "false",
        status_up:
          credential.metadata?.status_up !== undefined
            ? String(credential.metadata?.status_up)
            : "1",
        vendor_filters: getVendorFiltersFieldValue(credential.metadata),
        exclude_descriptions: Array.isArray(credential.metadata?.exclude_descriptions)
          ? (credential.metadata.exclude_descriptions as string[]).join(", ")
          : "",
        active:
          credential.metadata?.active !== undefined
            ? String(Boolean(credential.metadata?.active))
            : "true",
        cvaas_url: (credential.metadata?.cvaas_url as string) || "",
      });
    } else {
      form.reset({
        name: "",
        credential_type: "ssh_password",
        username: "",
        password: "",
        ssh_key: "",
        api_token: "",
        service_name: "",
        description: "",
        source_id: "",
        host: "",
        port: "17774",
        swis_path: "/SolarWinds/InformationService/v3/Json",
        verify_ssl: "false",
        status_up: "1",
        vendor_filters: "Cisco, Arista Networks",
        exclude_descriptions: "",
        active: "true",
        cvaas_url: "",
      });
    }
  }, [credential, form]);

  // Create mutation
  const createMutation = useMutation({
    mutationFn: credentialsApi.create,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["credentials"] });
      toast.success("Credential created successfully");
      onClose();
      form.reset();
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to create credential");
    },
  });

  // Update mutation
  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: any }) =>
      credentialsApi.update(id, data),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["credentials"] });
      const isCvaasCredential =
        variables.data?.metadata?.service_name?.toLowerCase() === "cvaas";
      if (isCvaasCredential) {
        setShowCvaasUpdateNotice(true);
      } else {
        toast.success("Credential updated successfully");
        onClose();
        form.reset();
      }
    },
    onError: (error: any) => {
      toast.error(error.message || "Failed to update credential");
    },
  });

  const onSubmit = (values: CredentialFormValues) => {
    const serviceName = values.service_name?.trim();
    const metadata: Record<string, unknown> = {};

    if (serviceName) {
      metadata.service_name = serviceName;
    }
    if (values.description?.trim()) {
      metadata.description = values.description.trim();
    }

    if (
      values.credential_type === "username_password" &&
      serviceName?.toLowerCase() === "solarwinds"
    ) {
      if (values.source_id?.trim()) {
        metadata.source_id = values.source_id.trim();
      }
      if (values.host?.trim()) {
        metadata.host = values.host.trim();
      }
      if (values.port?.trim()) {
        const port = Number(values.port);
        if (!Number.isNaN(port)) {
          metadata.port = port;
        }
      }
      if (values.swis_path?.trim()) {
        metadata.swis_path = values.swis_path.trim();
      }
      if (values.status_up?.trim() !== "") {
        const statusUp = Number(values.status_up);
        if (!Number.isNaN(statusUp)) {
          metadata.status_up = statusUp;
        }
      }
      if (values.vendor_filters?.trim()) {
        metadata.vendor_filters = values.vendor_filters
          .split(",")
          .map((s) => s.trim())
          .filter((s) => s.length > 0);
      }
      if (values.exclude_descriptions?.trim()) {
        metadata.exclude_descriptions = values.exclude_descriptions
          .split(",")
          .map((s) => s.trim())
          .filter((s) => s.length > 0);
      }
      metadata.verify_ssl = values.verify_ssl === "true";
      metadata.active = values.active !== "false";
    }

    if (values.credential_type === "api_token" && serviceName?.toLowerCase() === "cvaas") {
      if (values.cvaas_url?.trim()) {
        metadata.cvaas_url = values.cvaas_url.trim();
      }
    }

    const data: CreateCredentialRequest = {
      name: values.name,
      credential_type: values.credential_type,
      username: values.username || undefined,
      password: values.password || undefined,
      ssh_key: values.ssh_key || undefined,
      api_token: values.api_token || undefined,
      metadata: Object.keys(metadata).length > 0 ? metadata : undefined,
    };

    if (isEditing && credential) {
      updateMutation.mutate({ id: credential.id, data });
    } else {
      createMutation.mutate(data);
    }
  };

  const isLoading = createMutation.isPending || updateMutation.isPending;

  return (
    <>
    <AlertDialog open={showCvaasUpdateNotice} onOpenChange={setShowCvaasUpdateNotice}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle className="flex items-center gap-2">
            <Info className="h-5 w-5 text-blue-500" />
            CVaaS Credential Updated
          </AlertDialogTitle>
          <AlertDialogDescription>
            The CVaaS credential has been updated successfully. Note that the
            cached CVaaS client connection may take a few minutes to refresh.
            Ongoing backup operations will continue to use the previous
            credentials until the cache expires.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogAction
            onClick={() => {
              setShowCvaasUpdateNotice(false);
              onClose();
              form.reset();
            }}
          >
            OK
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {isEditing ? "Edit Credential" : "Create Credential"}
          </DialogTitle>
          <DialogDescription>
            {isEditing
              ? "Update credential information. Sensitive data will be encrypted and stored securely."
              : "Create a new credential. Sensitive data will be encrypted and stored securely."}
          </DialogDescription>
        </DialogHeader>

        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
            {/* Name */}
            <FormField
              control={form.control}
              name="name"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Name *</FormLabel>
                  <FormControl>
                    <Input placeholder="e.g., Production SSH Key" {...field} />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              )}
            />

            {/* Credential Type */}
            <FormField
              control={form.control}
              name="credential_type"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Type *</FormLabel>
                  <Select
                    data-testid="credential-type-select"
                    onValueChange={field.onChange}
                    value={field.value}
                  >
                    <FormControl>
                      <SelectTrigger>
                        <SelectValue placeholder="Select credential type" />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      {CREDENTIAL_TYPES.map((type) => (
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

            {/* Service Name & Description */}
            {(selectedType === "api_token" ||
              selectedType === "username_password") && (
              <>
                <FormField
                  control={form.control}
                  name="service_name"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Service Name</FormLabel>
                      <Select
                        data-testid="service-name-select"
                        value={serviceSelectValue}
                        onValueChange={(value) => {
                          if (value === "none") {
                            field.onChange("");
                            return;
                          }
                          if (value === "other") {
                            if (
                              !field.value ||
                              BUILTIN_SERVICE_NAMES.has(
                                String(field.value).trim().toLowerCase()
                              )
                            ) {
                              field.onChange("");
                            }
                            return;
                          }
                          field.onChange(value);
                        }}
                      >
                        <FormControl>
                          <SelectTrigger>
                            <SelectValue placeholder="Select service name" />
                          </SelectTrigger>
                        </FormControl>
                        <SelectContent>
                          <SelectItem value="none">None</SelectItem>
                          {SERVICE_NAME_OPTIONS.map((option) => (
                            <SelectItem key={option.value} value={option.value}>
                              {option.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      {serviceSelectValue === "other" && (
                        <FormControl>
                          <Input
                            className="mt-2"
                            placeholder="Enter custom service name"
                            value={field.value || ""}
                            onChange={field.onChange}
                          />
                        </FormControl>
                      )}
                      <FormDescription>
                        Used for integration matching and filtering.
                      </FormDescription>
                      <FormMessage />
                    </FormItem>
                  )}
                />
                <FormField
                  control={form.control}
                  name="description"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Description</FormLabel>
                      <FormControl>
                        <Input placeholder="Optional description" {...field} />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </>
            )}

            {/* Service-specific Metadata Fields */}
            <ServiceMetadataFields
              serviceName={selectedServiceName ?? ""}
              credentialType={selectedType}
              form={form}
            />

            {/* Username - shown for ssh_password, username_password */}
            {(selectedType === "ssh_password" ||
              selectedType === "username_password") && (
              <FormField
                control={form.control}
                name="username"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Username</FormLabel>
                    <FormControl>
                      <Input placeholder="e.g., admin" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            )}

            {/* Password - shown for ssh_password, username_password */}
            {(selectedType === "ssh_password" ||
              selectedType === "username_password") && (
              <FormField
                control={form.control}
                name="password"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Password{" "}
                      {isEditing ? "(leave empty to keep unchanged)" : ""}
                    </FormLabel>
                    <FormControl>
                      <div className="relative">
                        <Input
                          type={showPassword ? "text" : "password"}
                          placeholder={
                            isEditing
                              ? "Enter new password..."
                              : "Enter password..."
                          }
                          {...field}
                        />
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="absolute right-0 top-0 h-full px-3 py-2 hover:bg-transparent"
                          onClick={() => setShowPassword(!showPassword)}
                        >
                          {showPassword ? (
                            <EyeOff className="h-4 w-4" />
                          ) : (
                            <Eye className="h-4 w-4" />
                          )}
                        </Button>
                      </div>
                    </FormControl>
                    <FormDescription>
                      Password will be encrypted and stored securely. Original
                      value cannot be viewed.
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />
            )}

            {/* SSH Key - shown for ssh_key */}
            {selectedType === "ssh_key" && (
              <FormField
                control={form.control}
                name="ssh_key"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      SSH Private Key{" "}
                      {isEditing ? "(leave empty to keep unchanged)" : ""}
                    </FormLabel>
                    <FormControl>
                      <Textarea
                        placeholder="-----BEGIN RSA PRIVATE KEY-----&#10;...&#10;-----END RSA PRIVATE KEY-----"
                        className="font-mono text-xs"
                        rows={8}
                        {...field}
                      />
                    </FormControl>
                    <FormDescription>
                      Paste the complete SSH private key. It will be encrypted
                      and stored securely.
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />
            )}

            {/* API Token - shown for api_token */}
            {selectedType === "api_token" && (
              <FormField
                control={form.control}
                name="api_token"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      API Token{" "}
                      {isEditing ? "(leave empty to keep unchanged)" : ""}
                    </FormLabel>
                    <FormControl>
                      <div className="relative">
                        <Input
                          type={showApiToken ? "text" : "password"}
                          placeholder={
                            isEditing
                              ? "Enter new token..."
                              : "Enter API token..."
                          }
                          {...field}
                        />
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="absolute right-0 top-0 h-full px-3 py-2 hover:bg-transparent"
                          onClick={() => setShowApiToken(!showApiToken)}
                        >
                          {showApiToken ? (
                            <EyeOff className="h-4 w-4" />
                          ) : (
                            <Eye className="h-4 w-4" />
                          )}
                        </Button>
                      </div>
                    </FormControl>
                    <FormDescription>
                      API token will be encrypted and stored securely. Original
                      value cannot be viewed.
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />
            )}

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
                {isEditing ? "Update" : "Create"}
              </Button>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
    </>
  );
}
