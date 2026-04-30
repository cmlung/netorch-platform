# Frontend Infrastructure Usage Guide

## API Client (`api.ts`)

A unified HTTP client that provides token management, error handling,
and automatic token refresh.

### Basic Usage

```typescript
import apiClient, { handleApiError, ApiResponse } from "@/lib/api";

// GET
const response = await apiClient.get<ApiResponse<User>>("/auth/me");
const user = response.data.data;

// POST
const response = await apiClient.post<ApiResponse<LoginResponse>>(
  "/auth/login",
  {
    email: "user@example.com",
    password: "password123",
  }
);

// Error handling
try {
  await apiClient.post("/some-endpoint", data);
} catch (error) {
  const errorMessage = handleApiError(error);
  console.error(errorMessage);
}
```

### Token Management

```typescript
import { tokenManager } from "@/lib/api";

// Get the current token
const token = tokenManager.getToken();

// Set a token
tokenManager.setToken("your-jwt-token");

// Clear all tokens
tokenManager.clearTokens();
```

## React Query (`queryClient.ts`)

Data caching and state management.

### Basic Usage

```typescript
import { useQuery, useMutation } from '@tanstack/react-query';
import { queryKeys, queryClient } from '@/lib/queryClient';
import apiClient from '@/lib/api';

// Query — fetch data
function useDevices() {
  return useQuery({
    queryKey: queryKeys.devices.list(),
    queryFn: async () => {
      const response = await apiClient.get('/devices');
      return response.data.data;
    },
  });
}

// Mutation — mutate data
function useCreateDevice() {
  return useMutation({
    mutationFn: async (data: CreateDeviceRequest) => {
      const response = await apiClient.post('/devices', data);
      return response.data.data;
    },
    onSuccess: () => {
      // Refetch the devices list
      queryClient.invalidateQueries({ queryKey: queryKeys.devices.all });
    },
  });
}

// Using it inside a component
function DeviceList() {
  const { data: devices, isLoading, error } = useDevices();
  const createDevice = useCreateDevice();

  if (isLoading) return <div>Loading...</div>;
  if (error) return <div>Error: {error.message}</div>;

  return (
    <div>
      {devices.map(device => (
        <div key={device.id}>{device.hostname}</div>
      ))}
    </div>
  );
}
```

## Auth Store (`useAuth.ts`)

Zustand-based authentication state.

### Basic Usage

```typescript
import { useAuth, useUser, useIsAuthenticated } from '@/hooks/useAuth';

// Inside a component
function LoginForm() {
  const { login, isLoading, error } = useAuth();

  const handleSubmit = async (data: LoginRequest) => {
    try {
      await login(data);
      // On success, redirect
      router.push('/dashboard');
    } catch (error) {
      // The error is already stored in the auth store
      console.error('Login failed');
    }
  };

  return (
    <form onSubmit={handleSubmit}>
      {/* form fields */}
      {error && <div className="error">{error}</div>}
      <button type="submit" disabled={isLoading}>
        {isLoading ? 'Loading...' : 'Login'}
      </button>
    </form>
  );
}

// Fetch the current user
function UserProfile() {
  const user = useUser();
  const isAuthenticated = useIsAuthenticated();

  if (!isAuthenticated) {
    return <div>Please login</div>;
  }

  return (
    <div>
      <h1>Welcome, {user?.username}</h1>
      <p>Email: {user?.email}</p>
    </div>
  );
}

// Logout
function LogoutButton() {
  const { logout } = useAuth();

  const handleLogout = async () => {
    await logout();
    router.push('/login');
  };

  return <button onClick={handleLogout}>Logout</button>;
}
```

## WebSocket Client (`websocket.ts`)

WebSocket connection management with automatic reconnect and
message subscription.

### Basic Usage

```typescript
import { createExecutionWebSocket, WebSocketStatus } from '@/lib/websocket';
import { useEffect, useState } from 'react';

function ExecutionMonitor({ executionId }: { executionId: string }) {
  const [status, setStatus] = useState<string>('pending');
  const [logs, setLogs] = useState<string[]>([]);

  useEffect(() => {
    // Open a WebSocket
    const ws = createExecutionWebSocket(executionId);

    // Subscribe to status updates
    const unsubscribeStatus = ws.on('status_update', (data) => {
      setStatus(data.status);
    });

    // Subscribe to log updates
    const unsubscribeLogs = ws.on('log_update', (data) => {
      setLogs((prev) => [...prev, data.log]);
    });

    // Connect
    ws.connect();

    // Cleanup
    return () => {
      unsubscribeStatus();
      unsubscribeLogs();
      ws.disconnect();
    };
  }, [executionId]);

  return (
    <div>
      <div>Status: {status}</div>
      <div>
        <h3>Logs:</h3>
        {logs.map((log, index) => (
          <div key={index}>{log}</div>
        ))}
      </div>
    </div>
  );
}
```

### Custom WebSocket Connection

```typescript
import { WebSocketClient, WebSocketStatus } from "@/lib/websocket";

const ws = new WebSocketClient({
  url: "ws://localhost:8000/ws/custom",
  reconnectInterval: 3000,
  maxReconnectAttempts: 10,
  heartbeatInterval: 30000,
  onOpen: () => console.log("Connected"),
  onClose: () => console.log("Disconnected"),
  onError: (error) => console.error("Error:", error),
  onStatusChange: (status) => console.log("Status:", status),
});

// Connect
ws.connect();

// Subscribe to a message type
const unsubscribe = ws.on("message_type", (data) => {
  console.log("Received:", data);
});

// Send a message
ws.send("message_type", { key: "value" });

// Unsubscribe
unsubscribe();

// Disconnect
ws.disconnect();
```

## Environment Variables

Set in `.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
```

## Complete Example: Login Flow

```typescript
'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/hooks/useAuth';
import { handleApiError } from '@/lib/api';

export default function LoginPage() {
  const router = useRouter();
  const { login, isLoading, error, clearError } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();

    try {
      await login({ email, password });
      router.push('/dashboard');
    } catch (error) {
      // The error is already handled in the auth store.
      console.error('Login failed:', handleApiError(error));
    }
  };

  return (
    <div>
      <h1>Login</h1>
      <form onSubmit={handleSubmit}>
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="Email"
          required
        />
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Password"
          required
        />
        {error && <div className="error">{error}</div>}
        <button type="submit" disabled={isLoading}>
          {isLoading ? 'Loading...' : 'Login'}
        </button>
      </form>
    </div>
  );
}
```
