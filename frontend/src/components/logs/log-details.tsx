import type { LogEntry } from "@/types/log";

interface LogDetailsProps {
  log: LogEntry;
}

export function LogDetails({ log }: LogDetailsProps) {
  return (
    <div className="mt-4 pl-9 space-y-3">
      {log.stack_trace && (
        <div>
          <h4 className="text-sm font-semibold mb-2">Stack Trace</h4>
          <pre className="text-xs bg-muted p-3 rounded overflow-x-auto">
            {log.stack_trace}
          </pre>
        </div>
      )}

      <div>
        <h4 className="text-sm font-semibold mb-2">Full Details</h4>
        <pre className="text-xs bg-muted p-3 rounded overflow-x-auto">
          {JSON.stringify(log, null, 2)}
        </pre>
      </div>
    </div>
  );
}
