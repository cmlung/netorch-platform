import type { AgentSegment } from "@/hooks/useAgentChat";

import { getMessageTranscriptText } from "./agentTranscript";
import { markdownToPlainText } from "./markdownToPlainText";

export type ChatExportFormat = "json" | "text" | "csv";

interface ExportableMessage {
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: Date;
  segments?: AgentSegment[];
}

interface ExportableDevice {
  id: string;
  hostname: string;
  ip_address: string;
  device_type: string;
}

interface ChatExportPayload {
  timestamp: string;
  devices: ExportableDevice[];
  messages: {
    role: ExportableMessage["role"];
    content: string;
    timestamp: string;
    segments?: AgentSegment[];
  }[];
}

function buildChatExportPayload(
  messages: ExportableMessage[],
  devices: ExportableDevice[],
  exportedAt: Date,
): ChatExportPayload {
  return {
    timestamp: exportedAt.toISOString(),
    devices,
    messages: messages.map((message) => ({
      role: message.role,
      content: getMessageTranscriptText(message.content, message.segments),
      segments: message.segments?.length ? message.segments : undefined,
      timestamp: message.timestamp.toISOString(),
    })),
  };
}

function serializeDevicesAsText(devices: ExportableDevice[]): string {
  if (devices.length === 0) return "Devices: none";

  const lines = devices.map(
    (device) => `- ${device.hostname} (${device.ip_address}) [${device.device_type}]`,
  );
  return ["Devices:", ...lines].join("\n");
}

function serializeMessagesAsText(payload: ChatExportPayload): string {
  return payload.messages
    .map(
      (message) =>
        `[${message.timestamp}] ${message.role.toUpperCase()}\n${markdownToPlainText(message.content)}`.trimEnd(),
    )
    .join("\n\n");
}

function escapeCsvField(value: string): string {
  return `"${value.replaceAll("\"", "\"\"")}"`;
}

function normalizeCsvContent(value: string): string {
  const normalized = value.replace(/\s*\n\s*/g, " ").replace(/\s{2,}/g, " ").trim();
  // Defense-in-depth: prevent CSV formula injection (OWASP).
  // Prefix high-risk characters that trigger formula execution in spreadsheet apps.
  return /^[=+\-@]/.test(normalized) ? `'${normalized}` : normalized;
}

function serializePayloadAsCsv(payload: ChatExportPayload): string {
  const header = ["timestamp", "role", "content"];
  const rows = payload.messages.map((message) =>
    [
      escapeCsvField(message.timestamp),
      escapeCsvField(message.role),
      escapeCsvField(normalizeCsvContent(message.content)),
    ].join(","),
  );

  return "\uFEFF" + [header.join(","), ...rows].join("\n");
}

export function buildChatExportFile(
  format: ChatExportFormat,
  messages: ExportableMessage[],
  devices: ExportableDevice[],
  exportedAt: Date = new Date(),
): {
  content: string;
  mimeType: string;
  fileExtension: "json" | "txt" | "csv";
} {
  const payload = buildChatExportPayload(messages, devices, exportedAt);

  if (format === "json") {
    return {
      content: JSON.stringify(payload, null, 2),
      mimeType: "application/json",
      fileExtension: "json",
    };
  }

  if (format === "text") {
    const sections = [
      `Exported At: ${payload.timestamp}`,
      serializeDevicesAsText(payload.devices),
      "Messages:",
      serializeMessagesAsText(payload),
    ];

    return {
      content: sections.join("\n\n").trim(),
      mimeType: "text/plain;charset=utf-8",
      fileExtension: "txt",
    };
  }

  return {
    content: serializePayloadAsCsv(payload),
    mimeType: "text/csv;charset=utf-8",
    fileExtension: "csv",
  };
}
