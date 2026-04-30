"use client";

import React, { useState } from "react";
import type { LogEntry as LogEntryType } from "@/types/log";
import { LogEntry } from "./log-entry";
import { LogDetails } from "./log-details";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";

interface LogsListProps {
  logs: LogEntryType[];
}

export function LogsList({ logs }: LogsListProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);

  return (
    <Table>
      <TableBody>
        {logs.map((log, index) => {
          const logId = log.request_id || `${log.timestamp}-${index}`;
          const isExpanded = expandedId === logId;

          return (
            <React.Fragment key={logId}>
              <LogEntry
                log={log}
                onClick={() => setExpandedId(isExpanded ? null : logId)}
              />
              {isExpanded && (
                <TableRow>
                  <TableCell colSpan={7}>
                    <LogDetails log={log} />
                  </TableCell>
                </TableRow>
              )}
            </React.Fragment>
          );
        })}
      </TableBody>
    </Table>
  );
}
