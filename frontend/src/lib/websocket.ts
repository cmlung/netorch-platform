// WebSocket 連接狀態
export enum WebSocketStatus {
  CONNECTING = "connecting",
  CONNECTED = "connected",
  DISCONNECTED = "disconnected",
  ERROR = "error",
}

// WebSocket 訊息類型
export interface WebSocketMessage<T = unknown> {
  type: string;
  data: T;
  timestamp?: string;
}

// WebSocket 事件處理器
export type WebSocketEventHandler<T = unknown> = (data: T) => void;

// WebSocket Client 設定
export interface WebSocketClientConfig {
  url: string;
  reconnectInterval?: number;
  maxReconnectAttempts?: number;
  heartbeatInterval?: number;
  onOpen?: () => void;
  onClose?: () => void;
  onError?: (error: Event) => void;
  onStatusChange?: (status: WebSocketStatus) => void;
}

/**
 * WebSocket Client 類別
 * 提供自動重連、心跳檢測、訊息訂閱等功能
 */
class WebSocketClient {
  private ws: WebSocket | null = null;
  private url: string;
  private reconnectInterval: number;
  private maxReconnectAttempts: number;
  private reconnectAttempts: number = 0;
  private heartbeatInterval: number;
  private heartbeatTimer: NodeJS.Timeout | null = null;
  private reconnectTimer: NodeJS.Timeout | null = null;
  private status: WebSocketStatus = WebSocketStatus.DISCONNECTED;
  private eventHandlers: Map<string, Set<WebSocketEventHandler>> = new Map();
  private config: WebSocketClientConfig;
  private isManualClose: boolean = false;

  constructor(config: WebSocketClientConfig) {
    this.config = config;
    this.url = config.url;
    this.reconnectInterval = config.reconnectInterval || 3000;
    this.maxReconnectAttempts = config.maxReconnectAttempts || 10;
    this.heartbeatInterval = config.heartbeatInterval || 30000;
  }

  /**
   * 連接 WebSocket
   */
  connect(): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      console.warn("WebSocket is already connected");
      return;
    }

    this.isManualClose = false;
    this.setStatus(WebSocketStatus.CONNECTING);

    try {
      // 建立 WebSocket 連接，改由 cookie-based session 驗證
      this.ws = new WebSocket(this.url);

      // 連接成功
      this.ws.onopen = () => {
        console.log("WebSocket connected");
        this.reconnectAttempts = 0;
        this.setStatus(WebSocketStatus.CONNECTED);
        this.startHeartbeat();
        this.config.onOpen?.();
      };

      // 接收訊息
      this.ws.onmessage = (event) => {
        try {
          const message: WebSocketMessage = JSON.parse(event.data);
          this.handleMessage(message);
        } catch (error) {
          console.error("Failed to parse WebSocket message:", error);
        }
      };

      // 連接關閉
      this.ws.onclose = () => {
        console.log("WebSocket disconnected");
        this.setStatus(WebSocketStatus.DISCONNECTED);
        this.stopHeartbeat();
        this.config.onClose?.();

        // 如果不是手動關閉，嘗試重連
        if (!this.isManualClose) {
          this.attemptReconnect();
        }
      };

      // 連接錯誤
      this.ws.onerror = (error) => {
        if (process.env.NODE_ENV !== "production") {
          console.error("WebSocket error:", error, {
            readyState: this.ws?.readyState,
            url: this.ws?.url,
          });
        }
        this.setStatus(WebSocketStatus.ERROR);
        this.config.onError?.(error);
      };
    } catch (error) {
      console.error("Failed to create WebSocket connection:", error);
      this.setStatus(WebSocketStatus.ERROR);
      this.attemptReconnect();
    }
  }

  /**
   * 關閉 WebSocket 連接
   */
  disconnect(): void {
    this.isManualClose = true;
    this.stopHeartbeat();
    this.clearReconnectTimer();

    if (this.ws) {
      // Remove all event handlers BEFORE closing to prevent spurious
      // onerror/onclose callbacks during the async close handshake.
      this.ws.onopen = null;
      this.ws.onmessage = null;
      this.ws.onerror = null;
      this.ws.onclose = null;
      this.ws.close();
      this.ws = null;
    }

    this.setStatus(WebSocketStatus.DISCONNECTED);
  }

  /**
   * 發送訊息
   */
  send<T = unknown>(type: string, data: T): void {
    if (this.ws?.readyState !== WebSocket.OPEN) {
      console.warn("WebSocket is not connected, cannot send message");
      return;
    }

    const message: WebSocketMessage<T> = {
      type,
      data,
      timestamp: new Date().toISOString(),
    };

    this.ws.send(JSON.stringify(message));
  }

  /**
   * 訂閱特定類型的訊息
   */
  on<T = unknown>(type: string, handler: WebSocketEventHandler<T>): () => void {
    if (!this.eventHandlers.has(type)) {
      this.eventHandlers.set(type, new Set());
    }

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    this.eventHandlers.get(type)!.add(handler as any);

    // 返回取消訂閱函數
    return () => {
      this.off(type, handler);
    };
  }

  /**
   * 取消訂閱
   */
  off<T = unknown>(type: string, handler: WebSocketEventHandler<T>): void {
    const handlers = this.eventHandlers.get(type);
    if (handlers) {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      handlers.delete(handler as any);
      if (handlers.size === 0) {
        this.eventHandlers.delete(type);
      }
    }
  }

  /**
   * 取得當前連接狀態
   */
  getStatus(): WebSocketStatus {
    return this.status;
  }

  /**
   * 檢查是否已連接
   */
  isConnected(): boolean {
    return this.status === WebSocketStatus.CONNECTED;
  }

  /**
   * 處理接收到的訊息
   */
  private handleMessage(message: WebSocketMessage): void {
    const handlers = this.eventHandlers.get(message.type);
    if (handlers) {
      handlers.forEach((handler) => {
        try {
          handler(message.data);
        } catch (error) {
          console.error(
            `Error in message handler for type "${message.type}":`,
            error
          );
        }
      });
    }
  }

  /**
   * 設定連接狀態
   */
  private setStatus(status: WebSocketStatus): void {
    this.status = status;
    this.config.onStatusChange?.(status);
  }

  /**
   * 嘗試重新連接
   */
  private attemptReconnect(): void {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.error("Max reconnect attempts reached");
      return;
    }

    this.reconnectAttempts++;
    console.log(
      `Attempting to reconnect (${this.reconnectAttempts}/${this.maxReconnectAttempts})...`
    );

    this.reconnectTimer = setTimeout(() => {
      this.connect();
    }, this.reconnectInterval);
  }

  /**
   * 清除重連計時器
   */
  private clearReconnectTimer(): void {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  /**
   * 開始心跳檢測
   */
  private startHeartbeat(): void {
    this.stopHeartbeat();

    this.heartbeatTimer = setInterval(() => {
      if (this.ws?.readyState === WebSocket.OPEN) {
        this.send("ping", {});
      }
    }, this.heartbeatInterval);
  }

  /**
   * 停止心跳檢測
   */
  private stopHeartbeat(): void {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }
}

// WebSocket URL 設定
export const WS_BASE_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

/**
 * 建立 Execution WebSocket 連接
 */
export function createExecutionWebSocket(executionId: string): WebSocketClient {
  return new WebSocketClient({
    url: `${WS_BASE_URL}/executions/${executionId}`,
    reconnectInterval: 3000,
    maxReconnectAttempts: 10,
    heartbeatInterval: 30000,
  });
}

/**
 * 建立 Execution Run WebSocket 連接
 */
export function createExecutionRunWebSocket(runId: string): WebSocketClient {
  return new WebSocketClient({
    url: `${WS_BASE_URL}/execution-runs/${runId}`,
    reconnectInterval: 3000,
    maxReconnectAttempts: 10,
    heartbeatInterval: 30000,
  });
}

/**
 * 建立 Notifications WebSocket 連接
 */
export function createNotificationsWebSocket(): WebSocketClient {
  return new WebSocketClient({
    url: `${WS_BASE_URL}/notifications`,
    reconnectInterval: 3000,
    maxReconnectAttempts: 10,
    heartbeatInterval: 30000,
  });
}

/**
 * 建立 Task Executions WebSocket 連接
 * 用於監控特定 Task 的所有執行進度
 */
export function createTaskExecutionsWebSocket(taskId: string): WebSocketClient {
  return new WebSocketClient({
    url: `${WS_BASE_URL}/tasks/${taskId}/executions`,
    reconnectInterval: 3000,
    maxReconnectAttempts: 10,
    heartbeatInterval: 30000,
  });
}

/** Create WebSocket for agent run progress (accepts lifecycle callback overrides) */
export function createAgentWebSocket(
  runId: string,
  overrides?: Partial<WebSocketClientConfig>,
): WebSocketClient {
  return new WebSocketClient({
    url: `${WS_BASE_URL}/agent/${runId}`,
    reconnectInterval: 3000,
    maxReconnectAttempts: 5,  // Agent run has a clear end point
    heartbeatInterval: 30000,
    ...overrides,
  });
}

// 匯出 WebSocketClient 類別
export { WebSocketClient };
