import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ChevronRight, Server, Activity, Copy } from "lucide-react";
import type { LogEntry as LogEntryType } from "@/types/log";
import { TableCell, TableRow } from "@/components/ui/table";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { toast } from "sonner";

interface LogEntryProps {
  log: LogEntryType;
  onClick: (log: LogEntryType) => void;
}

const levelColors: Record<string, "destructive" | "outline" | "default" | "secondary"> = {
  ERROR: "destructive",
  WARN: "outline",
  INFO: "default",
  DEBUG: "secondary",
  error: "destructive",
  warning: "outline",
  info: "default",
  debug: "secondary",
};

export function LogEntry({ log, onClick }: LogEntryProps) {
  // Normalize level to uppercase for display
  const displayLevel = log.level?.toUpperCase() || "INFO";
  const colorKey = log.level || "INFO";

  const copyToClipboard = (e: React.MouseEvent, text: string, label: string) => {
    e.stopPropagation();
    navigator.clipboard.writeText(text);
    toast.success(`${label} copied to clipboard`);
  };

  const getInitials = (name: string) => {
    return name
      .split(" ")
      .map((n) => n[0])
      .join("")
      .toUpperCase()
      .slice(0, 2);
  };

  return (
    <TableRow 
      className="hover:bg-muted/50 cursor-pointer group" 
      onClick={() => onClick(log)}
    >
      <TableCell className="font-mono text-xs whitespace-nowrap text-muted-foreground w-[180px]">
        {new Date(log.timestamp).toLocaleString()}
      </TableCell>
      
      <TableCell className="w-[100px]">
        <Badge variant={levelColors[colorKey] || levelColors[colorKey.toLowerCase()] || "default"}>
          {displayLevel}
        </Badge>
      </TableCell>
      
      <TableCell className="max-w-[400px]">
        <div className="flex flex-col gap-1">
          <span className="font-medium truncate" title={log.event}>
            {log.event}
          </span>
          {log.message && (
            <span className="text-xs text-muted-foreground truncate" title={log.message}>
              {log.message}
            </span>
          )}
          {log.error_message && (
            <span className="text-xs text-destructive truncate font-medium">
              {log.error_type}: {log.error_message}
            </span>
          )}
        </div>
      </TableCell>

      {/* Smart Cells for Context */}
      <TableCell>
        <div className="flex items-center gap-2">
          {/* User Smart Cell */}
          {log.user_name ? (
            <HoverCard>
              <HoverCardTrigger asChild>
                <div className="flex items-center gap-2 px-2 py-1 rounded-full hover:bg-muted transition-colors cursor-help" onClick={(e) => e.stopPropagation()}>
                  <Avatar className="h-6 w-6">
                    <AvatarFallback className="text-[10px] bg-primary/10 text-primary">
                      {getInitials(log.user_name)}
                    </AvatarFallback>
                  </Avatar>
                  <span className="text-xs font-medium">{log.user_name}</span>
                </div>
              </HoverCardTrigger>
              <HoverCardContent className="w-80">
                <div className="flex justify-between space-x-4">
                  <Avatar>
                    <AvatarFallback>{getInitials(log.user_name)}</AvatarFallback>
                  </Avatar>
                  <div className="space-y-1">
                    <h4 className="text-sm font-semibold">{log.user_name}</h4>
                    <p className="text-sm text-muted-foreground">
                      User ID:
                    </p>
                    <div className="flex items-center gap-2 bg-muted p-1 rounded">
                      <code className="text-xs font-mono">{log.user_id}</code>
                      <Button variant="ghost" size="icon" className="h-4 w-4" onClick={(e) => copyToClipboard(e, log.user_id!, "User ID")}>
                        <Copy className="h-3 w-3" />
                      </Button>
                    </div>
                  </div>
                </div>
              </HoverCardContent>
            </HoverCard>
          ) : log.user_id ? (
             <span className="text-xs font-mono text-muted-foreground" title={log.user_id}>
               {log.user_id.slice(0, 8)}...
             </span>
          ) : (
            <span className="text-xs text-muted-foreground">-</span>
          )}
        </div>
      </TableCell>

      <TableCell>
        <div className="flex items-center gap-2">
           {/* Device Smart Cell */}
           {log.device_name ? (
            <HoverCard>
              <HoverCardTrigger asChild>
                <div className="flex items-center gap-2 px-2 py-1 rounded-md hover:bg-muted transition-colors cursor-help" onClick={(e) => e.stopPropagation()}>
                  <Server className="h-4 w-4 text-muted-foreground" />
                  <span className="text-xs font-medium">{log.device_name}</span>
                </div>
              </HoverCardTrigger>
              <HoverCardContent className="w-80">
                <div className="flex justify-between space-x-4">
                  <div className="space-y-1 w-full">
                    <h4 className="text-sm font-semibold flex items-center gap-2">
                      <Server className="h-4 w-4" /> {log.device_name}
                    </h4>
                    <div className="space-y-2 mt-2">
                      <div>
                        <p className="text-xs text-muted-foreground">Device ID:</p>
                        <div className="flex items-center gap-2 bg-muted p-1 rounded">
                          <code className="text-xs font-mono truncate flex-1">{log.device_id}</code>
                          <Button variant="ghost" size="icon" className="h-4 w-4" onClick={(e) => copyToClipboard(e, log.device_id!, "Device ID")}>
                            <Copy className="h-3 w-3" />
                          </Button>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </HoverCardContent>
            </HoverCard>
          ) : log.device_id ? (
             <span className="text-xs font-mono text-muted-foreground" title={log.device_id}>
               {log.device_id.slice(0, 8)}...
             </span>
          ) : (
            <span className="text-xs text-muted-foreground">-</span>
          )}
        </div>
      </TableCell>

      <TableCell>
         {/* Task Smart Cell */}
         {log.task_name ? (
            <div className="flex items-center gap-2" title={log.task_name}>
              <Activity className="h-4 w-4 text-muted-foreground" />
              <span className="text-xs font-medium truncate max-w-[120px]">{log.task_name}</span>
            </div>
          ) : log.task_id ? (
             <span className="text-xs font-mono text-muted-foreground" title={log.task_id}>
               {log.task_id.slice(0, 8)}...
             </span>
          ) : (
            <span className="text-xs text-muted-foreground">-</span>
          )}
      </TableCell>

      <TableCell className="w-[50px]">
        <Button variant="ghost" size="icon" className="h-8 w-8 opacity-0 group-hover:opacity-100 transition-opacity">
          <ChevronRight className="h-4 w-4" />
        </Button>
      </TableCell>
    </TableRow>
  );
}
