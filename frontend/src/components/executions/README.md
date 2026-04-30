# Execution Components

This directory contains the UI components related to task execution
history.

## Components

### ExecutionList

List component for execution records. Features:

- **Tabular display** — shows every execution record in a table
- **Status filtering** — filter by status (pending, running, completed,
  failed, skipped)
- **Auto-refresh** — refreshes every 5 seconds to keep the view current
- **Pagination** — supports paging through large result sets
- **Actions**:
  - View details — click a row to open the full detail view
  - Retry — retry a failed execution
  - Cancel — cancel a running execution

**Props:**

- `taskId?: string` — optional; filter to a specific task
- `deviceId?: string` — optional; filter to a specific device

**Examples:**

```tsx
import { ExecutionList } from "@/components/executions/ExecutionList";

// All executions
<ExecutionList />

// Executions for a specific task
<ExecutionList taskId="task-123" />

// Executions for a specific device
<ExecutionList deviceId="device-456" />
```

### ExecutionDetail

Detail component for a single execution. Features:

- **Full record** — status, timestamps, duration, retry count, etc.
- **Live updates** — receives status and log updates over WebSocket
- **Log streaming** — streams logs live while a task is running
- **Error details** — surfaces the failure reason when execution fails
- **Output** — shows execution output (JSON)
- **Actions**:
  - Retry — retry a failed execution
  - Cancel — cancel a running execution

**Props:**

- `executionId: string` — required

**Example:**

```tsx
import { ExecutionDetail } from "@/components/executions/ExecutionDetail";

<ExecutionDetail executionId="execution-123" />;
```

### ExecutionRunList

List component for execution runs (batches). Features:

- **Batch overview** — summarizes each run
- **Quick navigation** — jump to a run's detail page
- **Status badges** — display run status and trigger type

**Props:** none.

**Example:**

```tsx
import { ExecutionRunList } from "@/components/executions/ExecutionRunList";

<ExecutionRunList />
```

### ExecutionRunDetail

Detail component for a single execution run. Features:

- **Summary header** — totals for success, failure, running, pending,
  and cancelled
- **Progress tracking** — completion ratio and timing
- **Error aggregation** — groups failures by `reason_code` with filter
  support
- **Actions**:
  - Retry failed items
  - Cancel in-flight items
- **Live updates** — counters update over WebSocket
- **Monitoring view** — Region → Site → Devices grouping with search
  and filter
- **Drawer detail** — click a device row for a summary plus a link to
  the full execution detail

**Props:**

- `runId: string` — required

**Example:**

```tsx
import { ExecutionRunDetail } from "@/components/executions/ExecutionRunDetail";

<ExecutionRunDetail runId="run-123" />;
```

## Pages

### `/executions`

- Uses `ExecutionList` to show individual executions.
- Links to `/executions/runs` as a secondary entry point.

### `/executions/runs`

- Uses `ExecutionRunList` to show batch runs.
- Click a run to open `/executions/runs/[id]`.

### `/executions/runs/[id]`

- Uses `ExecutionRunDetail` for batch monitoring and per-device
  drill-down.

## Features

### Real-time Updates

`ExecutionDetail` uses a WebSocket connection for live updates:

1. **Status updates** — transitions (pending → running →
   completed/failed) auto-update the UI.
2. **Log streaming** — logs stream live while the task is running.
3. **Auto-reconnect** — reconnects automatically if the connection
   drops.

### Status Indicators

Execution status uses distinct colors and icons:

- **Pending** (gray) — waiting to run
- **Running** (blue) — in progress (animated)
- **Completed** (green) — succeeded
- **Failed** (red) — failed
- **Skipped** (yellow) — skipped

### Auto-refresh

`ExecutionList` polls every 5 seconds to keep the view current, which
is useful when monitoring live tasks.

## API Integration

These components call the backend through `@/lib/api/executions`:

- `executionsApi.list()` — list executions
- `executionsApi.get()` — get a single execution
- `executionsApi.getLogs()` — fetch execution logs
- `executionsApi.retry()` — retry a failed execution
- `executionsApi.cancel()` — cancel a running execution

Run-level APIs:

- `executionRunsApi.list()` — list runs
- `executionRunsApi.get()` — get a run's detail
- `executionRunsApi.retryFailed()` — retry failed items in a run
- `executionRunsApi.cancel()` — cancel in-flight items in a run

## WebSocket Integration

`ExecutionDetail` uses `@/lib/websocket` to open a WebSocket:

```typescript
import { createExecutionWebSocket } from "@/lib/websocket";

const ws = createExecutionWebSocket(executionId);

// Listen for status updates
ws.on("status", (data) => {
  // handle status update
});

// Listen for log updates
ws.on("log", (data) => {
  // handle log update
});

ws.connect();
```

`ExecutionRunDetail` opens a run-level WebSocket:

```typescript
import { createExecutionRunWebSocket } from "@/lib/websocket";

const ws = createExecutionRunWebSocket(runId);

ws.on("run_status", (data) => {
  // handle run counters
});

ws.connect();
```

## Requirements Coverage

These components cover:

- **Requirement 12: Task Execution Tracking**
  - Track status and results
  - Record start/end times and duration
  - Store execution logs
  - Support filtering and querying

- **Requirement 20: Real-time Execution Status Updates**
  - WebSocket-based live updates
  - Push status transitions in real time
  - Stream logs in real time
  - Automatic reconnect

## Notes

- `ExecutionList` auto-refreshes but does not open a WebSocket (to
  avoid connection sprawl).
- `ExecutionDetail` only opens a WebSocket for executions in
  `running` or `pending` state.
- WebSocket connections are cleaned up on component unmount.
- The log display area auto-scrolls to the newest log line.
