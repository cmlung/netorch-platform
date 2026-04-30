"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertCircle, CheckCircle, Loader2, MinusCircle, RotateCw } from "lucide-react";

import { executionsApi } from "@/lib/api/executions";
import { configsApi } from "@/lib/api/configs";
import { PierreDiffViewer } from "@/components/executions/PierreDiffViewer";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface ExecutionFullDiffProps {
  executionId: string;
}

export function ExecutionFullDiff({ executionId }: ExecutionFullDiffProps) {
  const { data: execution, isLoading: isExecutionLoading } = useQuery({
    queryKey: ["execution", executionId],
    queryFn: () => executionsApi.get(executionId),
  });

  const preConfigId =
    typeof execution?.output?.pre_config_id === "string"
      ? execution.output.pre_config_id
      : undefined;
  const preConfigError =
    typeof execution?.output?.pre_config_error === "string"
      ? execution.output.pre_config_error
      : undefined;
  const rollbackError =
    typeof execution?.output?.rollback_error === "string"
      ? execution.output.rollback_error
      : undefined;
  const postConfigId =
    typeof execution?.output?.post_config_id === "string"
      ? execution.output.post_config_id
      : undefined;
  const rollbackConfigId =
    typeof execution?.output?.rollback_config_id === "string"
      ? execution.output.rollback_config_id
      : undefined;
  const diffRightId = postConfigId ?? rollbackConfigId;
  const hasDiffPair = !!preConfigId && !!diffRightId;
  const configUnchanged = hasDiffPair && preConfigId === diffRightId;
  const shouldLoadDiffData = hasDiffPair && !configUnchanged;

  const getDiffUnavailableReason = (): string | null => {
    if (preConfigError) {
      return "Diff is unavailable because pre-change capture failed.";
    }
    if (!preConfigId) {
      return "Diff is unavailable because no pre-change config is available.";
    }
    if (!diffRightId) {
      return "Diff is unavailable because no post-execution config is available.";
    }
    return null;
  };

  const diffUnavailableReason = getDiffUnavailableReason();

  const {
    data: diffResult,
    isLoading: isDiffLoading,
    isError: isDiffError,
  } = useQuery({
    queryKey: ["config-diff", preConfigId, diffRightId],
    queryFn: () => configsApi.getDiff(preConfigId!, diffRightId!),
    enabled: shouldLoadDiffData,
  });

  const {
    data: preConfig,
    isLoading: isPreConfigLoading,
    isError: isPreConfigError,
  } = useQuery({
    queryKey: ["config", preConfigId],
    queryFn: () => configsApi.get(preConfigId!),
    enabled: shouldLoadDiffData,
  });

  const {
    data: postOrRollbackConfig,
    isLoading: isPostConfigLoading,
    isError: isPostConfigError,
  } = useQuery({
    queryKey: ["config", diffRightId],
    queryFn: () => configsApi.get(diffRightId!),
    enabled: shouldLoadDiffData,
  });

  const hasDiffHunks = /(^|\n)@@\s/.test(diffResult?.diff_content ?? "");
  const hasDiffLoadError = isDiffError || isPreConfigError || isPostConfigError;
  const noChangesDetected = configUnchanged || (!!diffResult && !hasDiffHunks);
  const isFullDiffLoading =
    isDiffLoading || isPreConfigLoading || isPostConfigLoading;
  const originalContent = preConfig?.content;
  const modifiedContent = postOrRollbackConfig?.content;
  const hasFullContents =
    typeof originalContent === "string" &&
    typeof modifiedContent === "string";

  if (isExecutionLoading) {
    return (
      <div className="flex items-center justify-center p-8">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (!execution) {
    return (
      <div className="rounded-lg border border-destructive bg-destructive/10 p-4">
        <p className="text-sm text-destructive">Execution not found</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="border-b">
          <CardTitle className="text-lg font-semibold">Full Configuration Diff</CardTitle>
        </CardHeader>
        <CardContent className="p-4 space-y-4">
          <div className="text-sm">
            <span className="text-muted-foreground">Device: </span>
            <span className="font-medium">
              {execution.device?.hostname ?? execution.device_id ?? "Unknown Device"}
            </span>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg border bg-muted/30 p-3">
              <div className="text-xs text-muted-foreground">Pre-change</div>
              {preConfigId ? (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-emerald-600">
                  <CheckCircle className="h-3 w-3" />
                  Available
                </div>
              ) : preConfigError ? (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-red-500">
                  <AlertCircle className="h-3 w-3" />
                  Failed
                </div>
              ) : (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <MinusCircle className="h-3 w-3" />
                  N/A
                </div>
              )}
            </div>

            <div className="rounded-lg border bg-muted/30 p-3">
              <div className="text-xs text-muted-foreground">Post-change</div>
              {postConfigId ? (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-emerald-600">
                  <CheckCircle className="h-3 w-3" />
                  Available
                </div>
              ) : rollbackConfigId ? (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-yellow-600">
                  <RotateCw className="h-3 w-3" />
                  Rollback
                </div>
              ) : (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <MinusCircle className="h-3 w-3" />
                  N/A
                </div>
              )}
            </div>

            <div className="rounded-lg border bg-muted/30 p-3">
              <div className="text-xs text-muted-foreground">Diff</div>
              {configUnchanged ? (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <MinusCircle className="h-3 w-3" />
                  No Changes
                </div>
              ) : isFullDiffLoading ? (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  Loading
                </div>
              ) : hasDiffHunks ? (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-emerald-600">
                  <CheckCircle className="h-3 w-3" />
                  Available
                </div>
              ) : noChangesDetected ? (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <MinusCircle className="h-3 w-3" />
                  No Changes
                </div>
              ) : (
                <div className="mt-1 inline-flex items-center gap-1 text-xs text-muted-foreground">
                  <MinusCircle className="h-3 w-3" />
                  N/A
                </div>
              )}
            </div>
          </div>
          {diffUnavailableReason && (
            <div className="text-xs text-red-500">{diffUnavailableReason}</div>
          )}
          {preConfigError && (
            <div className="text-xs text-red-500">
              Pre-change config capture failed: {preConfigError}
            </div>
          )}
          {rollbackError && (
            <div className="text-xs text-red-500">Rollback failed: {rollbackError}</div>
          )}
        </CardContent>
      </Card>

      {noChangesDetected ? (
        <Card>
          <CardContent className="p-4 text-sm text-muted-foreground">
            No configuration changes detected for this execution.
          </CardContent>
        </Card>
      ) : diffUnavailableReason ? (
        <Card>
          <CardContent className="p-4 text-sm text-muted-foreground">
            Full diff is unavailable for this execution.
          </CardContent>
        </Card>
      ) : hasDiffLoadError ? (
        <Card className="border-destructive/40">
          <CardContent className="p-4 text-sm text-destructive">
            Unable to load config diff for full diff view.
          </CardContent>
        </Card>
      ) : isFullDiffLoading ? (
        <Card>
          <CardContent className="p-4">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading full diff...
            </div>
          </CardContent>
        </Card>
      ) : hasDiffHunks && hasFullContents ? (
        <div id="full-diff-section">
          <PierreDiffViewer
            originalContent={originalContent}
            modifiedContent={modifiedContent}
            patch={diffResult?.diff_content ?? ""}
            originalLabel="Pre-change Config"
            modifiedLabel={postConfigId ? "Post-change Config" : "Rollback Config"}
          />
        </div>
      ) : (
        <Card>
          <CardContent className="p-4 text-sm text-muted-foreground">
            Full diff data is not ready yet.
          </CardContent>
        </Card>
      )}
    </div>
  );
}
