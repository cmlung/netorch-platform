"use client";

import { FileText, ImageIcon, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { Attachment } from "@/lib/api/ai";

interface AttachmentPreviewProps {
  attachments: Attachment[];
  onRemove: (index: number) => void;
}

export function AttachmentPreview({ attachments, onRemove }: AttachmentPreviewProps) {
  if (attachments.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 px-3 pt-2">
      {attachments.map((attachment, index) => (
        <div
          key={`${attachment.filename}-${index}`}
          className="flex items-center gap-2 rounded-md border bg-muted px-2 py-1 text-xs"
        >
          {attachment.type === "image" ? (
            <ImageIcon className="h-3 w-3" />
          ) : (
            <FileText className="h-3 w-3" />
          )}
          <span className="max-w-[140px] truncate">{attachment.filename}</span>
          <span className="text-muted-foreground">
            {Math.ceil((attachment.type === "image" ? attachment.data.length * 0.75 : attachment.data.length) / 1024)}KB
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-4 w-4 p-0"
            onClick={() => onRemove(index)}
            aria-label={`Remove ${attachment.filename}`}
          >
            <X className="h-3 w-3" />
          </Button>
        </div>
      ))}
    </div>
  );
}
