import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { toast } from "sonner";
import { WS_BASE_URL } from "@/lib/websocket";
import type { DeviceTarget } from "@/types/task";

export interface DeviceExecutionStatus {
  device: DeviceTarget;
  status: "pending" | "running" | "completed" | "failed";
  execution_id?: string;
  error?: string;
}

export interface ExecutionProgress {
  total: number;
  completed: number;
  failed: number;
  running: number;
  pending: number;
}

export type ConnectionStatus = "connecting" | "connected" | "disconnected" | "error";

interface UseTaskExecutionReturn {
  executionStarted: boolean;
  deviceStatuses: DeviceExecutionStatus[];
  progress: ExecutionProgress;
  connectionStatus: ConnectionStatus;
  lastError: string | null;
  failedDeviceIds: string[];
  startMonitoring: (taskId: string, initialDevices: DeviceTarget[], runId?: string) => void;
  resetExecution: () => void;
  closeConnection: () => void;
  reconnect: () => void;
}

export function useTaskExecution(): UseTaskExecutionReturn {
  const [executionStarted, setExecutionStarted] = useState(false);
  const [deviceStatuses, setDeviceStatuses] = useState<DeviceExecutionStatus[]>([]);
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>("disconnected");
  const [lastError, setLastError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const currentTaskIdRef = useRef<string | null>(null);
  const currentRunIdRef = useRef<string | null>(null);
  const currentDevicesRef = useRef<DeviceTarget[]>([]);

  // Derive progress from device statuses
  const progress: ExecutionProgress = {
    total: deviceStatuses.length,
    completed: deviceStatuses.filter((ds) => ds.status === "completed").length,
    failed: deviceStatuses.filter((ds) => ds.status === "failed").length,
    running: deviceStatuses.filter((ds) => ds.status === "running").length,
    pending: deviceStatuses.filter((ds) => ds.status === "pending").length,
  };

  // Derive failed device IDs
  const failedDeviceIds = useMemo(() => {
    return deviceStatuses
      .filter((ds) => ds.status === "failed")
      .map((ds) => ds.device.id);
  }, [deviceStatuses]);

  const closeConnection = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setConnectionStatus("disconnected");
  }, []);

  const resetExecution = useCallback(() => {
    closeConnection();
    setExecutionStarted(false);
    setDeviceStatuses([]);
    setLastError(null);
    currentTaskIdRef.current = null;
    currentRunIdRef.current = null;
    currentDevicesRef.current = [];
  }, [closeConnection]);

  const connectWebSocket = useCallback((taskId: string, runId: string | null) => {
    // Close existing connection
    if (wsRef.current) {
      wsRef.current.close();
    }

    setConnectionStatus("connecting");
    setLastError(null);

    // Connect WebSocket using WS_BASE_URL from websocket lib
    const wsUrl = `${WS_BASE_URL}/tasks/${taskId}/executions`;

    try {
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        console.log("WebSocket connected");
        setConnectionStatus("connected");
        setLastError(null);
      };

      ws.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data);
          const { type, data, execution_id, run_id } = message;

          // Ignore events from old/parallel runs when current monitoring run is known.
          if (runId && run_id !== runId) {
            return;
          }

          if (type === "status") {
            const { device_id, status } = data || {};
            // Handle system task (device_id is null)
            const targetDeviceId = device_id || "system";

            if (status) {
              setDeviceStatuses((prev) =>
                prev.map((ds) => {
                  if (ds.device.id === targetDeviceId) {
                    return {
                      ...ds,
                      status: status,
                      execution_id: execution_id,
                    };
                  }
                  return ds;
                })
              );
            }
          } else if (type === "complete") {
            const { error, status } = data || {};
            if (execution_id) {
              setDeviceStatuses((prev) =>
                prev.map((ds) => {
                  if (ds.execution_id === execution_id) {
                    return {
                      ...ds,
                      status: status || ds.status,
                      error: error,
                    };
                  }
                  return ds;
                })
              );
            }
          } else if (type === "progress") {
            // Handle progress updates if needed
            const { completed, total } = data || {};
            console.log(`Progress: ${completed}/${total}`);
          }
        } catch (error) {
          console.error("Failed to parse WebSocket message:", error);
        }
      };

      ws.onerror = (error) => {
        console.error("WebSocket error:", error);
        setConnectionStatus("error");
        setLastError("WebSocket connection error");
        toast.error("WebSocket connection error");
      };

      ws.onclose = () => {
        console.log("WebSocket disconnected");
        if (connectionStatus !== "error") {
          setConnectionStatus("disconnected");
        }
      };
    } catch (error) {
      console.error("Failed to connect WebSocket:", error);
      setConnectionStatus("error");
      setLastError("Failed to connect to execution monitor");
      toast.error("Failed to connect to execution monitor");
    }
  }, [connectionStatus]);

  const startMonitoring = useCallback((taskId: string, initialDevices: DeviceTarget[], runId?: string) => {
    // Store for reconnection
    currentTaskIdRef.current = taskId;
    currentRunIdRef.current = runId ?? null;
    currentDevicesRef.current = initialDevices;

    // Initialize statuses
    const statuses: DeviceExecutionStatus[] = initialDevices.map((device) => ({
      device,
      status: "pending",
    }));
    setDeviceStatuses(statuses);
    setExecutionStarted(true);

    // Connect WebSocket
    connectWebSocket(taskId, currentRunIdRef.current);
  }, [connectWebSocket]);

  const reconnect = useCallback(() => {
    if (currentTaskIdRef.current) {
      connectWebSocket(currentTaskIdRef.current, currentRunIdRef.current);
    }
  }, [connectWebSocket]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      closeConnection();
    };
  }, [closeConnection]);

  return {
    executionStarted,
    deviceStatuses,
    progress,
    connectionStatus,
    lastError,
    failedDeviceIds,
    startMonitoring,
    resetExecution,
    closeConnection,
    reconnect,
  };
}
