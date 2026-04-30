"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { tasksApi } from "@/lib/api/tasks";
import { scriptsApi } from "@/lib/api/scripts";
import type { Task, CreateTaskRequest, UpdateTaskRequest } from "@/types/task";
import { TASK_TYPES } from "@/types/task";
import { CodeEditor, type CodeEditorRef } from "@/components/editor/CodeEditor";
import { ScriptSelector } from "@/components/scripts/ScriptSelector";
import type { Script } from "@/types/script";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { TargetSelector } from "./TargetSelector";
import { CredentialSelector } from "@/components/credentials/CredentialSelector";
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "sonner";
import { Loader2, Plus, X } from "lucide-react";

// Form validation schema
const taskFormSchema = z
  .object({
    name: z.string().min(1, "Task name is required").max(255),
    task_type: z.enum(["ansible", "python", "ios_command"]),
    script_content: z.string().optional(),
    script_id: z.string().optional(),
    script_source: z.enum(["inline", "library"]).default("inline"),
    timeout: z.number().min(1).max(86400).default(3600),
    max_retries: z.number().min(0).max(10).default(0),
    interval: z.number().min(1).max(3600).default(60),
    backoff_factor: z.number().min(1).max(10).default(1),
    max_interval: z.number().min(1).max(86400).default(3600),
    retry_on: z.array(z.string()).default([]),
    rollback_script: z.string().optional(),
    credential_id: z.string().optional(),
  })
  .superRefine((data, ctx) => {
    if (data.script_source === "inline" && !data.script_content) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Script content is required for inline scripts",
        path: ["script_content"],
      });
    }
    if (data.script_source === "library" && !data.script_id) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Please select a script from the library",
        path: ["script_id"],
      });
    }
  });

type TaskFormValues = z.infer<typeof taskFormSchema>;

interface TaskFormProps {
  open: boolean;
  onClose: () => void;
  task?: Task | null;
  mode: "create" | "edit";
  initialScriptId?: string;
}

export function TaskForm({
  open,
  onClose,
  task,
  mode,
  initialScriptId,
}: TaskFormProps) {
  const queryClient = useQueryClient();
  const editorRef = useRef<CodeEditorRef>(null);
  const rollbackEditorRef = useRef<CodeEditorRef>(null);

  const [selectedDeviceIds, setSelectedDeviceIds] = useState<string[]>([]);
  const [selectedGroupIds, setSelectedGroupIds] = useState<string[]>([]);
  const [parameters, setParameters] = useState<
    Array<{ key: string; value: string }>
  >([]);
  const [newParamKey, setNewParamKey] = useState("");
  const [newParamValue, setNewParamValue] = useState("");
  const [selectedScript, setSelectedScript] = useState<Script | null>(null);
  const [retryOnRaw, setRetryOnRaw] = useState("");
  const [runWithoutTargets, setRunWithoutTargets] = useState(false);
  const [selectedDeviceTypes, setSelectedDeviceTypes] = useState<string[]>([]);

  // Form
  const form = useForm<TaskFormValues>({
    resolver: zodResolver(taskFormSchema),
    defaultValues: {
      name: "",
      task_type: "ansible",
      script_content: "",
      script_id: undefined,
      script_source: "inline",
      timeout: 3600,
      max_retries: 0,
      interval: 60,
      backoff_factor: 1,
      max_interval: 3600,
      retry_on: [],
      rollback_script: "",
      credential_id: undefined,
    },
  });

  const handleScriptSelect = useCallback(
    (script: Script) => {
      setSelectedScript(script);
      form.setValue("script_id", script.id);
      form.setValue("script_content", script.content);
      // Map script type to task type
      let taskType: "ansible" | "python" | "ios_command" = "python";
      if (script.script_type === "ansible") taskType = "ansible";
      else if (script.script_type === "python") taskType = "python";
      else if (script.script_type === "ios_command") taskType = "ios_command";

      form.setValue("task_type", taskType);
    },
    [form]
  );

  // Load script if initialScriptId is provided
  useEffect(() => {
    const loadScript = async () => {
      if (initialScriptId && mode === "create" && open) {
        try {
          const script = await scriptsApi.get(initialScriptId);
          handleScriptSelect(script);
          // Set source to library
          form.setValue("script_source", "library");
        } catch (error) {
          console.error("Failed to load initial script:", error);
          toast.error("Failed to load selected script");
        }
      }
    };

    loadScript();
  }, [initialScriptId, mode, open, handleScriptSelect, form]);

  // Load task data when editing — re-run on `open` change to re-init after dialog close/reopen
  useEffect(() => {
    if (task && mode === "edit" && open) {
      form.reset({
        name: task.name,
        task_type: task.task_type,
        script_content: task.script_content || "",
        script_id: task.script_id || undefined,
        script_source: task.script_id ? "library" : "inline",
        timeout: task.timeout,
        max_retries: task.retry_policy?.max_retries || 0,
        interval: task.retry_policy?.interval || 60,
        backoff_factor: task.retry_policy?.backoff_factor || 1,
        max_interval: task.retry_policy?.max_interval || 3600,
        retry_on: task.retry_policy?.retry_on || [],
        rollback_script: task.rollback_script || "",
        credential_id: task.credential_id || undefined,
      });

      setRetryOnRaw(task.retry_policy?.retry_on?.join(", ") || "");

      if (task.script) {
        setSelectedScript(task.script);
      }

      // Load parameters
      if (task.parameters) {
        const params = Object.entries(task.parameters).map(([key, value]) => ({
          key,
          value: String(value),
        }));
        setParameters(params);
      }

      // Load device_ids and group_ids from task
      setSelectedDeviceIds(task.devices?.map((d) => d.id) ?? []);
      setSelectedGroupIds(task.groups?.map((g) => g.id) ?? []);
      setSelectedDeviceTypes(task.target_device_types ?? []);
      setRunWithoutTargets(
        (task.devices?.length ?? 0) === 0 && (task.groups?.length ?? 0) === 0
      );
    }
  }, [task, mode, form, open]);

  // Create mutation
  const createMutation = useMutation({
    mutationFn: (data: CreateTaskRequest) => tasksApi.create(data),
    onSuccess: async () => {
      toast.success("Task created successfully");
      // Invalidate and refetch tasks
      await queryClient.invalidateQueries({ queryKey: ["tasks"] });
      handleClose();
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to create task");
    },
  });

  // Update mutation
  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdateTaskRequest }) =>
      tasksApi.update(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      toast.success("Task updated successfully");
      handleClose();
    },
    onError: (error: Error) => {
      toast.error(error.message || "Failed to update task");
    },
  });

  const handleClose = () => {
    form.reset();
    setSelectedDeviceIds([]);
    setSelectedGroupIds([]);
    setSelectedDeviceTypes([]);
    setRunWithoutTargets(false);
    setParameters([]);
    setNewParamKey("");
    setNewParamValue("");
    setSelectedScript(null);
    onClose();
  };

  const handleAddParameter = () => {
    if (newParamKey && newParamValue) {
      setParameters([
        ...parameters,
        { key: newParamKey, value: newParamValue },
      ]);
      setNewParamKey("");
      setNewParamValue("");
    }
  };

  const handleRemoveParameter = (index: number) => {
    setParameters(parameters.filter((_, i) => i !== index));
  };

  const handleFormat = async () => {
    if (editorRef.current) {
      await editorRef.current.formatDocument();
    }
  };

  const handleFormatRollback = async () => {
    if (rollbackEditorRef.current) {
      await rollbackEditorRef.current.formatDocument();
    }
  };

  const onSubmit = (values: TaskFormValues) => {
    // Validate that at least one target is selected
    if (!runWithoutTargets && selectedDeviceIds.length === 0 && selectedGroupIds.length === 0) {
      toast.error("Please select at least one device or group as target, or enable 'Run as System Task'");
      return;
    }

    // Convert parameters array to object
    const parametersObj = parameters.reduce(
      (acc, param) => {
        acc[param.key] = param.value;
        return acc;
      },
      {} as Record<string, string>
    );

    const requestData = {
      name: values.name,
      task_type: values.task_type,
      script_content: values.script_content || "", // Ensure string
      script_id:
        values.script_source === "library" ? values.script_id : undefined,
      parameters:
        Object.keys(parametersObj).length > 0 ? parametersObj : undefined,
      timeout: values.timeout,
      retry_policy:
        values.max_retries > 0
          ? {
              max_retries: values.max_retries,
              interval: values.interval,
              backoff_factor: values.backoff_factor,
              max_interval: values.max_interval,
              retry_on: values.retry_on,
            }
          : undefined,
      rollback_script: values.rollback_script || undefined,
      device_ids: selectedDeviceIds,
      group_ids: selectedGroupIds,
      credential_id: values.credential_id || undefined,
      // Target device types filter
      target_device_types: selectedDeviceTypes.length > 0 ? selectedDeviceTypes : undefined,
    };

    // In update mode, distinguish "no change" from "clear"
    if (mode === "edit" && task) {
      (requestData as any).target_device_types = selectedDeviceTypes.length > 0
        ? selectedDeviceTypes
        : (task.target_device_types ? [] : undefined); // [] = clear, undefined = no change
    }

    if (mode === "create") {
      createMutation.mutate(requestData as CreateTaskRequest);
    } else if (task) {
      updateMutation.mutate({
        id: task.id,
        data: requestData as UpdateTaskRequest,
      });
    }
  };

  const isLoading = createMutation.isPending || updateMutation.isPending;
  const taskType = form.watch("task_type");
  const scriptSource = form.watch("script_source");

  // Get editor language based on task type
  const getEditorLanguage = (type: string) => {
    switch (type) {
      case "ansible":
        return "yaml";
      case "python":
        return "python";
      case "ios_command":
        return "plaintext";
      default:
        return "python";
    }
  };

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-4xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {mode === "create" ? "Create Task" : "Edit Task"}
          </DialogTitle>
          <DialogDescription>
            {mode === "create"
              ? "Create a new automation task"
              : "Update task configuration"}
          </DialogDescription>
        </DialogHeader>

        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6">
            {/* Basic Information */}
            <div className="space-y-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Task Name</FormLabel>
                    <FormControl>
                      <Input placeholder="My automation task" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              <FormField
                control={form.control}
                name="task_type"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Task Type</FormLabel>
                    <Select
                      onValueChange={field.onChange}
                      value={field.value}
                    >
                      <FormControl>
                        <SelectTrigger>
                          <SelectValue placeholder="Select task type" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {TASK_TYPES.map((type) => (
                          <SelectItem key={type.value} value={type.value}>
                            {type.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormDescription>
                      {scriptSource === "library"
                        ? "Filter script library by type, or auto-set when selecting a script"
                        : "Choose the type of automation script"}
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>

            {/* Script Content */}
            <Tabs defaultValue="script" className="w-full">
              <TabsList>
                <TabsTrigger value="script">Script</TabsTrigger>
                <TabsTrigger value="rollback">Rollback (Optional)</TabsTrigger>
                <TabsTrigger value="targets">Targets</TabsTrigger>
                <TabsTrigger value="parameters">Parameters</TabsTrigger>
                <TabsTrigger value="advanced">Advanced</TabsTrigger>
              </TabsList>

              <TabsContent value="script" className="space-y-4">
                <FormField
                  control={form.control}
                  name="script_source"
                  render={({ field }) => (
                    <FormItem className="space-y-3">
                      <FormLabel>Script Source</FormLabel>
                      <FormControl>
                        <RadioGroup
                          onValueChange={field.onChange}
                          value={field.value}
                          className="flex flex-col space-y-1"
                        >
                          <FormItem className="flex items-center space-x-3 space-y-0">
                            <FormControl>
                              <RadioGroupItem value="inline" />
                            </FormControl>
                            <FormLabel className="font-normal">
                              Inline Script (Write code directly)
                            </FormLabel>
                          </FormItem>
                          <FormItem className="flex items-center space-x-3 space-y-0">
                            <FormControl>
                              <RadioGroupItem value="library" />
                            </FormControl>
                            <FormLabel className="font-normal">
                              Script Library (Select from saved scripts)
                            </FormLabel>
                          </FormItem>
                        </RadioGroup>
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />

                {scriptSource === "library" && (
                  <div className="space-y-4 border p-4 rounded-md">
                    <div className="flex items-center justify-between">
                      <div>
                        <FormLabel>Selected Script</FormLabel>
                        {selectedScript ? (
                          <div className="text-sm mt-1">
                            <span className="font-medium">
                              {selectedScript.name}
                            </span>
                            <Badge variant="outline" className="ml-2">
                              {selectedScript.script_type}
                            </Badge>
                          </div>
                        ) : (
                          <div className="text-sm text-muted-foreground mt-1">
                            No script selected
                          </div>
                        )}
                      </div>
                      <ScriptSelector
                        onSelect={handleScriptSelect}
                        selectedScriptId={selectedScript?.id}
                        scriptType={taskType}
                      />
                    </div>
                    <FormField
                      control={form.control}
                      name="script_id"
                      render={() => <FormMessage />}
                    />
                  </div>
                )}

                <div className="flex items-center justify-between">
                  <FormLabel>
                    {scriptSource === "library"
                      ? "Script Preview"
                      : "Script Content"}
                  </FormLabel>
                  {scriptSource === "inline" && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={handleFormat}
                    >
                      Format
                    </Button>
                  )}
                </div>
                <FormField
                  control={form.control}
                  name="script_content"
                  render={({ field }) => (
                    <FormItem>
                      <FormControl>
                        <CodeEditor
                          ref={editorRef}
                          value={field.value || ""}
                          onChange={field.onChange}
                          language={getEditorLanguage(taskType)}
                          height="400px"
                          enableAutocomplete={scriptSource === "inline"}
                          enableValidation={scriptSource === "inline"}
                          readOnly={scriptSource === "library"}
                        />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </TabsContent>

              <TabsContent value="rollback" className="space-y-2">
                <div className="flex items-center justify-between">
                  <FormLabel>Rollback Script (Optional)</FormLabel>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleFormatRollback}
                  >
                    Format
                  </Button>
                </div>
                <FormField
                  control={form.control}
                  name="rollback_script"
                  render={({ field }) => (
                    <FormItem>
                      <FormControl>
                        <CodeEditor
                          ref={rollbackEditorRef}
                          value={field.value || ""}
                          onChange={field.onChange}
                          language={getEditorLanguage(taskType)}
                          height="400px"
                          enableAutocomplete={true}
                          enableValidation={true}
                        />
                      </FormControl>
                      <FormDescription>
                        Script to execute if the main task fails
                      </FormDescription>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </TabsContent>

              <TabsContent value="targets" className="space-y-4">
                <div className="flex flex-row items-start space-x-3 space-y-0 rounded-md border p-4 mb-4">
                  <Checkbox
                    checked={runWithoutTargets}
                    onCheckedChange={(checked) => {
                      setRunWithoutTargets(checked as boolean);
                      if (checked) {
                        setSelectedDeviceIds([]);
                        setSelectedGroupIds([]);
                      }
                    }}
                  />
                  <div className="space-y-1 leading-none">
                    <FormLabel>Run as System Task (No Targets)</FormLabel>
                    <FormDescription>
                      Enable this for tasks that interact with cloud APIs or
                      don&apos;t require specific device targets.
                    </FormDescription>
                  </div>
                </div>

                <div
                  className={
                    runWithoutTargets ? "opacity-50 pointer-events-none" : ""
                  }
                >
                  <FormLabel>Target Devices and Groups</FormLabel>
                  <FormDescription className="mb-2">
                    Select devices or groups to execute this task on
                  </FormDescription>
                  <TargetSelector
                    selectedDeviceIds={selectedDeviceIds}
                    selectedGroupIds={selectedGroupIds}
                    onDeviceIdsChange={setSelectedDeviceIds}
                    onGroupIdsChange={setSelectedGroupIds}
                    preselectedDevices={task?.devices}
                    preselectedGroups={task?.groups}
                    selectedDeviceTypes={selectedDeviceTypes}
                    onDeviceTypesChange={setSelectedDeviceTypes}
                  />
                </div>
              </TabsContent>

              <TabsContent value="parameters" className="space-y-4">
                <div>
                  <FormLabel>Task Parameters</FormLabel>
                  <FormDescription className="mb-2">
                    Define key-value parameters for your task. These will be
                    available as environment variables prefixed with{" "}
                    <code className="relative rounded bg-muted px-[0.3rem] py-[0.2rem] font-mono text-sm font-semibold">
                      TASK_PARAM_
                    </code>{" "}
                    (e.g.,{" "}
                    <code className="relative rounded bg-muted px-[0.3rem] py-[0.2rem] font-mono text-sm font-semibold">
                      mist_org_id
                    </code>{" "}
                    becomes{" "}
                    <code className="relative rounded bg-muted px-[0.3rem] py-[0.2rem] font-mono text-sm font-semibold">
                      TASK_PARAM_MIST_ORG_ID
                    </code>
                    ).
                  </FormDescription>

                  {/* Existing parameters */}
                  {parameters.length > 0 && (
                    <div className="space-y-2 mb-4">
                      {parameters.map((param, index) => (
                        <div
                          key={index}
                          className="flex items-center gap-2 p-2 border rounded"
                        >
                          <Badge variant="outline">{param.key}</Badge>
                          <span className="flex-1 text-sm">{param.value}</span>
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            onClick={() => handleRemoveParameter(index)}
                          >
                            <X className="h-4 w-4" />
                          </Button>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Add new parameter */}
                  <div className="flex items-start gap-2">
                    <div className="flex-1">
                      <Input
                        placeholder="Parameter key"
                        value={newParamKey}
                        onChange={(e) => setNewParamKey(e.target.value)}
                      />
                      {newParamKey && (
                        <div className="text-[10px] text-muted-foreground mt-1 font-mono">
                          Env: TASK_PARAM_{newParamKey.toUpperCase()}
                        </div>
                      )}
                    </div>
                    <div className="flex-1">
                      <Input
                        placeholder="Parameter value"
                        value={newParamValue}
                        onChange={(e) => setNewParamValue(e.target.value)}
                      />
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={handleAddParameter}
                      disabled={!newParamKey || !newParamValue}
                    >
                      <Plus className="h-4 w-4 mr-2" />
                      Add
                    </Button>
                  </div>
                </div>
              </TabsContent>

              <TabsContent value="advanced" className="space-y-4">
                <FormField
                  control={form.control}
                  name="credential_id"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Default Credential (Optional)</FormLabel>
                      <FormControl>
                        <CredentialSelector
                          value={field.value}
                          onSelect={field.onChange}
                          label="" // Hide internal label as FormField provides one
                        />
                      </FormControl>
                      <FormDescription>
                        Credential to use for this task. Overrides device-specific credentials.
                      </FormDescription>
                      <FormMessage />
                    </FormItem>
                  )}
                />

                <FormField
                  control={form.control}
                  name="timeout"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Timeout (seconds)</FormLabel>
                      <FormControl>
                        <Input
                          type="number"
                          min={1}
                          max={86400}
                          {...field}
                          onChange={(e) =>
                            field.onChange(parseInt(e.target.value))
                          }
                        />
                      </FormControl>
                      <FormDescription>
                        Maximum execution time (1-86400 seconds)
                      </FormDescription>
                      <FormMessage />
                    </FormItem>
                  )}
                />

                <div className="grid grid-cols-2 gap-4">
                  <FormField
                    control={form.control}
                    name="max_retries"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Max Retries</FormLabel>
                        <FormControl>
                          <Input
                            type="number"
                            min={0}
                            max={10}
                            {...field}
                            onChange={(e) => {
                              const val = parseInt(e.target.value);
                              field.onChange(isNaN(val) ? 0 : val);
                            }}
                          />
                        </FormControl>
                        <FormDescription>0 to disable retries</FormDescription>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <FormField
                    control={form.control}
                    name="interval"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Initial Interval (s)</FormLabel>
                        <FormControl>
                          <Input
                            type="number"
                            min={1}
                            max={3600}
                            {...field}
                            onChange={(e) => {
                              const val = parseInt(e.target.value);
                              field.onChange(isNaN(val) ? 0 : val);
                            }}
                          />
                        </FormControl>
                        <FormDescription>
                          Wait time before first retry
                        </FormDescription>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <FormField
                    control={form.control}
                    name="backoff_factor"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Backoff Factor</FormLabel>
                        <FormControl>
                          <Input
                            type="number"
                            min={1}
                            max={10}
                            step={0.1}
                            {...field}
                            onChange={(e) => {
                              const val = parseFloat(e.target.value);
                              field.onChange(isNaN(val) ? 0 : val);
                            }}
                          />
                        </FormControl>
                        <FormDescription>
                          Multiplier for each retry (e.g. 2.0)
                        </FormDescription>
                        <FormMessage />
                      </FormItem>
                    )}
                  />

                  <FormField
                    control={form.control}
                    name="max_interval"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Max Interval (s)</FormLabel>
                        <FormControl>
                          <Input
                            type="number"
                            min={1}
                            max={86400}
                            {...field}
                            onChange={(e) => {
                              const val = parseInt(e.target.value);
                              field.onChange(isNaN(val) ? 0 : val);
                            }}
                          />
                        </FormControl>
                        <FormDescription>Cap on retry interval</FormDescription>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                </div>

                <FormField
                  control={form.control}
                  name="retry_on"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Retry On (Error Patterns)</FormLabel>
                      <FormControl>
                        <Input
                          placeholder="timeout, connection refused, auth failed"
                          value={retryOnRaw}
                          onChange={(e) => {
                            const val = e.target.value;
                            setRetryOnRaw(val);
                            field.onChange(
                              val
                                .split(",")
                                .map((s) => s.trim())
                                .filter((s) => s !== "")
                            );
                          }}
                        />
                      </FormControl>
                      <FormDescription>
                        Comma-separated error patterns to trigger retry (leave
                        empty for all errors)
                      </FormDescription>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </TabsContent>
            </Tabs>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={handleClose}
                disabled={isLoading}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={isLoading}>
                {isLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                {mode === "create" ? "Create Task" : "Update Task"}
              </Button>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  );
}
