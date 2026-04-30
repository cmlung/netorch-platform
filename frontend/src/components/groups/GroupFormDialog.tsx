"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import * as z from "zod";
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
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { groupsApi } from "@/lib/api/groups";
import type { DeviceGroup } from "@/types/group";
import { useState, useEffect } from "react";
import { Plus, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";

const formSchema = z.object({
  name: z
    .string()
    .min(1, "Name is required")
    .max(255, "Name cannot exceed 255 characters"),
  description: z
    .string()
    .max(1000, "Description cannot exceed 1000 characters")
    .optional(),
  variables: z.record(z.string()).optional(),
});

type FormValues = z.infer<typeof formSchema>;

interface GroupFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  group?: DeviceGroup;
  onSuccess?: () => void;
}

export function GroupFormDialog({
  open,
  onOpenChange,
  group,
  onSuccess,
}: GroupFormDialogProps) {
  const isEdit = !!group;

  const [variables, setVariables] = useState<
    Array<{ key: string; value: string }>
  >([]);
  const [newVarKey, setNewVarKey] = useState("");
  const [newVarValue, setNewVarValue] = useState("");

  const form = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      name: group?.name || "",
      description: group?.description || "",
      variables: (group?.variables || {}) as Record<string, string>,
    },
  });

  useEffect(() => {
    if (group?.variables) {
      const vars = Object.entries(group.variables).map(([key, value]) => ({
        key,
        value: String(value),
      }));
      setVariables(vars);
    }
  }, [group]);

  const handleAddVariable = () => {
    if (newVarKey && newVarValue) {
      setVariables([...variables, { key: newVarKey, value: newVarValue }]);
      setNewVarKey("");
      setNewVarValue("");
    }
  };

  const handleRemoveVariable = (index: number) => {
    setVariables(variables.filter((_, i) => i !== index));
  };

  // Create mutation
  const createMutation = useMutation({
    mutationFn: groupsApi.create,
    onSuccess: () => {
      toast.success("Device Group created successfully");
      form.reset();
      onSuccess?.();
    },
    onError: (error: Error) => {
      toast.error(`Failed to create: ${error.message}`);
    },
  });

  // Update mutation
  const updateMutation = useMutation({
    mutationFn: (data: FormValues) => groupsApi.update(group!.id, data),
    onSuccess: () => {
      toast.success("Device Group updated successfully");
      onSuccess?.();
    },
    onError: (error: Error) => {
      toast.error(`Failed to update: ${error.message}`);
    },
  });

  const onSubmit = (data: FormValues) => {
    // Convert variables array to object
    const variablesObj = variables.reduce(
      (acc, curr) => ({ ...acc, [curr.key]: curr.value }),
      {}
    );
    
    const submitData = { ...data, variables: variablesObj };

    if (isEdit) {
      updateMutation.mutate(submitData);
    } else {
      createMutation.mutate(submitData);
    }
  };

  const isLoading = createMutation.isPending || updateMutation.isPending;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[500px]">
        <DialogHeader>
          <DialogTitle>
            {isEdit ? "Edit Device Group" : "Create Device Group"}
          </DialogTitle>
          <DialogDescription>
            {isEdit
              ? "Update Device Group information"
              : "Create a new Device Group to manage multiple devices"}
          </DialogDescription>
        </DialogHeader>

        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
            <FormField
              control={form.control}
              name="name"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Name *</FormLabel>
                  <FormControl>
                    <Input placeholder="e.g., Production Switches" {...field} />
                  </FormControl>
                  <FormDescription>
                    Unique identifier for the group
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
                    <Textarea
                      placeholder="Describe the purpose of this group..."
                      rows={3}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Optional, explain the purpose or device types in this group
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <div className="space-y-4">
              <div>
                <FormLabel>Group Variables</FormLabel>
                <FormDescription className="mb-2">
                  Define variables that will be injected into scripts targeting
                  devices in this group.
                </FormDescription>

                {/* Existing variables */}
                {variables.length > 0 && (
                  <div className="space-y-2 mb-4">
                    {variables.map((variable, index) => (
                      <div
                        key={index}
                        className="flex items-center gap-2 p-2 border rounded"
                      >
                        <Badge variant="outline">{variable.key}</Badge>
                        <span className="flex-1 text-sm">{variable.value}</span>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => handleRemoveVariable(index)}
                        >
                          <X className="h-4 w-4" />
                        </Button>
                      </div>
                    ))}
                  </div>
                )}

                {/* Add new variable */}
                <div className="flex items-start gap-2">
                  <div className="flex-1">
                    <Input
                      placeholder="Variable Key (e.g. MIST_ORG_ID)"
                      value={newVarKey}
                      onChange={(e) => setNewVarKey(e.target.value)}
                    />
                  </div>
                  <div className="flex-1">
                    <Input
                      placeholder="Value"
                      value={newVarValue}
                      onChange={(e) => setNewVarValue(e.target.value)}
                    />
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={handleAddVariable}
                    disabled={!newVarKey || !newVarValue}
                  >
                    <Plus className="h-4 w-4 mr-2" />
                    Add
                  </Button>
                </div>
              </div>
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => onOpenChange(false)}
                disabled={isLoading}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={isLoading}>
                {isLoading ? "Processing..." : isEdit ? "Update" : "Create"}
              </Button>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
