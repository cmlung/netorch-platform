import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { AuditLog } from "@/types/audit-log";
import { format } from "date-fns";

interface AuditLogDetailsSheetProps {
  log: AuditLog | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function AuditLogDetailsSheet({
  log,
  open,
  onOpenChange,
}: AuditLogDetailsSheetProps) {
  if (!log) return null;

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-[400px] sm:w-[540px] overflow-y-auto">
        <SheetHeader>
          <SheetTitle>Audit Log Details</SheetTitle>
          <SheetDescription>
            {format(new Date(log.timestamp), "yyyy-MM-dd HH:mm:ss")}
          </SheetDescription>
        </SheetHeader>

        <div className="mt-6 space-y-6">
          {/* Basic Info */}
          <div className="space-y-2">
            <h4 className="text-sm font-medium text-muted-foreground">User</h4>
            <div className="text-sm">
              {log.username || "System"} <span className="text-muted-foreground">({log.user_id || "N/A"})</span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <h4 className="text-sm font-medium text-muted-foreground">Action</h4>
              <div className="text-sm font-medium">{log.action}</div>
            </div>
            <div className="space-y-2">
              <h4 className="text-sm font-medium text-muted-foreground">Resource</h4>
              <div className="text-sm">
                {log.resource}
                <span className="text-muted-foreground ml-2">
                  {/* Try to find a readable name in details */}
                  {log.details && (log.details as any).task_name ? `(${(log.details as any).task_name})` :
                   log.details && (log.details as any).device_name ? `(${(log.details as any).device_name})` :
                   log.details && (log.details as any).username ? `(${(log.details as any).username})` :
                   log.details && (log.details as any).hostname ? `(${(log.details as any).hostname})` :
                   log.details && (log.details as any).name ? `(${(log.details as any).name})` :
                   `(${log.resource_id || "N/A"})`}
                </span>
                
                {/* Only show ID if no readable name was found, or if it's a generic ID */}
                {!(log.details && ((log.details as any).task_name || (log.details as any).device_name || (log.details as any).username || (log.details as any).hostname || (log.details as any).name)) && log.resource_id && (
                  <div className="text-xs text-muted-foreground mt-1 font-mono">
                    ID: {log.resource_id}
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <h4 className="text-sm font-medium text-muted-foreground">IP Address</h4>
              <div className="text-sm">{log.ip_address || "N/A"}</div>
            </div>
            <div className="space-y-2">
              <h4 className="text-sm font-medium text-muted-foreground">User Agent</h4>
              <div className="text-sm truncate" title={log.user_agent || ""}>
                {log.user_agent || "N/A"}
              </div>
            </div>
          </div>

          {/* Details Section */}
          <div className="space-y-3">
            <h4 className="text-sm font-medium text-muted-foreground">Details</h4>
            
            {log.details && (log.details as any).old && (log.details as any).new ? (
              /* Diff View for Updates (unchanged) */
              <div className="border rounded-md overflow-hidden">
                <div className="grid grid-cols-2 bg-muted/50 p-2 text-xs font-medium border-b">
                  <div className="text-red-500">Before</div>
                  <div className="text-green-500">After</div>
                </div>
                <div className="max-h-[400px] overflow-y-auto">
                  {(() => {
                    // Recursive function to flatten and find differences
                    const getDiffs = (oldObj: any, newObj: any, prefix = ""): Array<{ key: string, oldVal: any, newVal: any }> => {
                      const diffs: Array<{ key: string, oldVal: any, newVal: any }> = [];
                      const allKeys = new Set([...Object.keys(oldObj || {}), ...Object.keys(newObj || {})]);

                      allKeys.forEach(key => {
                        const fullKey = prefix ? `${prefix}.${key}` : key;
                        const oldVal = oldObj?.[key];
                        const newVal = newObj?.[key];

                        // Helper to check if value is a plain object (not array, not null)
                        const isPlainObject = (v: any) => v !== null && typeof v === 'object' && !Array.isArray(v);

                        if (isPlainObject(oldVal) && isPlainObject(newVal)) {
                          // Recursively check nested objects
                          diffs.push(...getDiffs(oldVal, newVal, fullKey));
                        } else {
                          // Compare values
                          const oldStr = JSON.stringify(oldVal);
                          const newStr = JSON.stringify(newVal);
                          
                          if (oldStr !== newStr) {
                            diffs.push({ key: fullKey, oldVal, newVal });
                          }
                        }
                      });

                      return diffs;
                    };

                    const diffs = getDiffs((log.details as any).old, (log.details as any).new);

                    if (diffs.length === 0) {
                      return (
                        <div className="p-4 text-center text-muted-foreground text-xs">
                          No changes detected
                        </div>
                      );
                    }

                    return diffs.map(({ key, oldVal, newVal }) => {
                      // Helper to format values
                      const formatValue = (val: any) => {
                        if (val === null || val === undefined) return "null";
                        if (typeof val === 'object') return JSON.stringify(val, null, 2);
                        return String(val);
                      };

                      // Special handling for 'content' (scripts) - truncate if too long
                      const isContent = key.includes('content') || key.includes('script');
                      const displayOld = isContent && typeof oldVal === 'string' && oldVal.length > 200 
                        ? oldVal.substring(0, 200) + "... (truncated)" 
                        : formatValue(oldVal);
                      const displayNew = isContent && typeof newVal === 'string' && newVal.length > 200 
                        ? newVal.substring(0, 200) + "... (truncated)" 
                        : formatValue(newVal);

                      return (
                        <div key={key} className="grid grid-cols-2 border-b last:border-0 text-xs">
                          <div className="p-3 bg-red-500/5 border-r break-all">
                            <span className="font-semibold text-muted-foreground block mb-1 uppercase text-[10px] tracking-wider">{key}</span>
                            <pre className="font-mono text-red-600 whitespace-pre-wrap">{displayOld}</pre>
                          </div>
                          <div className="p-3 bg-green-500/5 break-all">
                            <span className="font-semibold text-muted-foreground block mb-1 uppercase text-[10px] tracking-wider">{key}</span>
                            <pre className="font-mono text-green-600 whitespace-pre-wrap">{displayNew}</pre>
                          </div>
                        </div>
                      );
                    });
                  })()}
                </div>
              </div>
            ) : (
              /* Standard Key-Value View with enhanced JSON support */
              <div className="border rounded-md overflow-hidden">
                <table className="w-full text-sm">
                  <tbody>
                    {log.details ? (
                      Object.entries(log.details)
                        .filter(([key]) => {
                          // Hide ID fields if corresponding Name fields exist
                          if (key.endsWith('_id')) {
                            const nameKey = key.replace('_id', '_name');
                            if ((log.details as any)[nameKey]) return false;
                          }
                          return true;
                        })
                        .map(([key, value]) => {
                        let displayValue = value;
                        let isJson = false;
                        
                        // Try to parse JSON strings
                        if (typeof value === 'string' && (value.startsWith('{') || value.startsWith('['))) {
                          try {
                            const parsed = JSON.parse(value);
                            displayValue = parsed;
                            isJson = true;
                          } catch {
                            // Keep original value if parse fails
                          }
                        } else if (typeof value === 'object' && value !== null) {
                          isJson = true;
                        }


                        // Special handling for 'devices' and 'executions' to use full width
                        if (key === 'devices' && Array.isArray(displayValue)) {
                          return (
                            <tr key={key} className="border-b last:border-0">
                              <td colSpan={2} className="p-0">
                                <div className="bg-muted/30 px-2 py-1.5 font-medium text-muted-foreground text-xs border-b border-muted/20">
                                  {key}
                                </div>
                                <div className="p-2">
                                  <div className="space-y-2 max-h-[300px] overflow-y-auto pr-2">
                                    {displayValue.map((device: any, i: number) => (
                                      <div key={i} className="flex flex-col gap-1 p-2 rounded-md border bg-background/50">
                                        <div className="flex items-center justify-between">
                                          <span className="font-medium text-foreground">{device.hostname || "Unknown Host"}</span>
                                        </div>
                                        <div className="text-xs text-muted-foreground">
                                          {device.ip_address || "No IP"}
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              </td>
                            </tr>
                          );
                        }

                        if (key === 'executions' && Array.isArray(displayValue)) {
                          return (
                            <tr key={key} className="border-b last:border-0">
                              <td colSpan={2} className="p-0">
                                <div className="bg-muted/30 px-2 py-1.5 font-medium text-muted-foreground text-xs border-b border-muted/20">
                                  {key}
                                </div>
                                <div className="p-2">
                                  <div className="space-y-2 max-h-[300px] overflow-y-auto pr-2">
                                    {displayValue.map((exec: any, i: number) => (
                                      <div key={i} className="flex flex-col gap-1 p-2 rounded-md border bg-background/50">
                                        <div className="flex items-center justify-between gap-2">
                                          <span className="font-medium text-foreground truncate" title={exec.task_name}>
                                            {exec.task_name || "Unknown Task"}
                                          </span>
                                          <span className={`shrink-0 px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${
                                            exec.status === 'failed' ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400' :
                                            exec.status === 'completed' ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' :
                                            'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-400'
                                          }`}>
                                            {exec.status}
                                          </span>
                                        </div>
                                        <div className="flex justify-between text-xs text-muted-foreground">
                                          <span>{exec.device || "Unknown Device"}</span>
                                          <span className="font-mono text-[10px] opacity-70">{exec.id?.split('-')[0]}...</span>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              </td>
                            </tr>
                          );
                        }

                        return (
                          <tr key={key} className="border-b last:border-0">
                            <td className="bg-muted/30 p-2 w-1/3 font-medium text-muted-foreground align-top">
                              {key}
                            </td>
                            <td className="p-2 font-mono text-xs break-all">
                              {isJson ? (
                                Array.isArray(displayValue) && displayValue.length > 0 && typeof displayValue[0] === 'object' ? (
                                  <div className="border rounded overflow-hidden">
                                    <table className="w-full text-xs">
                                      <thead className="bg-muted/50">
                                        <tr>
                                          {Object.keys(displayValue[0]).filter(k => k !== 'id').map(k => (
                                            <th key={k} className="p-1 text-left font-medium text-muted-foreground border-b">{k}</th>
                                          ))}
                                        </tr>
                                      </thead>
                                      <tbody>
                                        {displayValue.map((item: any, i: number) => (
                                          <tr key={i} className="border-b last:border-0">
                                            {Object.keys(displayValue[0]).filter(k => k !== 'id').map(k => (
                                              <td key={k} className="p-1 border-r last:border-r-0">
                                                {typeof item[k] === 'object' ? JSON.stringify(item[k]) : String(item[k])}
                                              </td>
                                            ))}
                                          </tr>
                                        ))}
                                      </tbody>
                                    </table>
                                  </div>
                                ) : (
                                  <div className="bg-muted/50 rounded p-2 overflow-x-auto">
                                    <pre className="whitespace-pre-wrap">{JSON.stringify(displayValue, null, 2)}</pre>
                                  </div>
                                )
                              ) : (
                                <span className="whitespace-pre-wrap">{String(displayValue)}</span>
                              )}
                            </td>
                          </tr>
                        );
                      })
                    ) : (
                      <tr>
                        <td className="p-4 text-center text-muted-foreground">
                          No details available
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}
