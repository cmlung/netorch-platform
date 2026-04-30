"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { Attachment } from "@/lib/api/ai";

export const MAX_ATTACHMENTS = 5;
export const MAX_IMAGE_SIZE = 5 * 1024 * 1024;
export const MAX_TEXT_SIZE = 1 * 1024 * 1024;
export const MAX_TOTAL_SIZE = 10 * 1024 * 1024;
const MAX_IMAGE_DIMENSION = 1568;
const JPEG_QUALITY = 0.85;

const IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/gif", "image/webp"]);
const TEXT_TYPES = new Set([
  "text/plain",
  "text/markdown",
  "text/csv",
  "application/json",
  "text/yaml",
]);

const EXTENSION_FALLBACK: Record<string, string> = {
  txt: "text/plain",
  md: "text/markdown",
  log: "text/plain",
  csv: "text/csv",
  json: "application/json",
  yaml: "text/yaml",
  yml: "text/yaml",
  conf: "text/plain",
  cfg: "text/plain",
};

function inferMediaType(file: File): string {
  if (IMAGE_TYPES.has(file.type) || TEXT_TYPES.has(file.type)) {
    return file.type;
  }
  const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
  return EXTENSION_FALLBACK[extension] ?? file.type;
}

function estimateAttachmentBytes(attachment: Attachment): number {
  if (attachment.type === "image") {
    return attachment.data.length;
  }
  return new TextEncoder().encode(attachment.data).length;
}

export function exceedsPayloadBudget(
  existing: Attachment[],
  incoming: Attachment[],
): boolean {
  const totalBytes = [...existing, ...incoming].reduce((sum, attachment) => {
    return sum + estimateAttachmentBytes(attachment);
  }, 0);
  return totalBytes > MAX_TOTAL_SIZE;
}

function readFileAsText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error("Failed to read file"));
    reader.readAsText(file);
  });
}

function readFileAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error("Failed to read file"));
    reader.readAsDataURL(file);
  });
}

async function resizeImage(file: File): Promise<{ data: string; mediaType: string }> {
  const dataUrl = await readFileAsDataUrl(file);
  const image = new Image();
  await new Promise<void>((resolve, reject) => {
    image.onload = () => resolve();
    image.onerror = () => reject(new Error("Failed to load image"));
    image.src = dataUrl;
  });

  const longEdge = Math.max(image.width, image.height);
  if (longEdge <= MAX_IMAGE_DIMENSION) {
    return { data: dataUrl.split(",")[1], mediaType: inferMediaType(file) };
  }

  const scale = MAX_IMAGE_DIMENSION / longEdge;
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Canvas unavailable");
  context.drawImage(image, 0, 0, canvas.width, canvas.height);

  const outputType = inferMediaType(file) === "image/png" ? "image/png" : "image/jpeg";
  const nextDataUrl = canvas.toDataURL(
    outputType,
    outputType === "image/jpeg" ? JPEG_QUALITY : undefined,
  );
  return { data: nextDataUrl.split(",")[1], mediaType: outputType };
}

export function useAttachments() {
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [error, setError] = useState<string | null>(null);
  const errorTimerRef = useRef<ReturnType<typeof setTimeout>>();

  const showError = useCallback((msg: string) => {
    clearTimeout(errorTimerRef.current);
    setError(msg);
    errorTimerRef.current = setTimeout(() => setError(null), 4000);
  }, []);

  // Cleanup timer on unmount to prevent setState on unmounted component
  useEffect(() => () => clearTimeout(errorTimerRef.current), []);

  const addFiles = useCallback(async (files: File[]) => {
    setError(null);

    if (attachments.length + files.length > MAX_ATTACHMENTS) {
      showError(`Cannot attach more than ${MAX_ATTACHMENTS} files.`);
      files = files.slice(0, MAX_ATTACHMENTS - attachments.length);
    }
    if (files.length === 0) return;

    const nextAttachments: Attachment[] = [];
    for (const file of files) {
      const mediaType = inferMediaType(file);
      if (IMAGE_TYPES.has(mediaType)) {
        if (file.size > MAX_IMAGE_SIZE) {
          showError(`Image "${file.name}" exceeds 5MB.`);
          continue;
        }
        const resized = await resizeImage(file);
        nextAttachments.push({
          type: "image",
          filename: file.name,
          media_type: resized.mediaType,
          data: resized.data,
        });
        continue;
      }

      if (TEXT_TYPES.has(mediaType)) {
        if (file.size > MAX_TEXT_SIZE) {
          showError(`Text attachment "${file.name}" exceeds 1MB.`);
          continue;
        }
        nextAttachments.push({
          type: "text_file",
          filename: file.name,
          media_type: mediaType,
          data: await readFileAsText(file),
        });
        continue;
      }

      showError(`Unsupported attachment type: ${file.name}`);
    }

    if (exceedsPayloadBudget(attachments, nextAttachments)) {
      showError("Total attachment payload exceeds 10MB.");
      return;
    }

    if (nextAttachments.length > 0) {
      setAttachments((prev) => [...prev, ...nextAttachments]);
    }
  }, [attachments]);

  const removeAttachment = useCallback((index: number) => {
    setAttachments((prev) => prev.filter((_, current) => current !== index));
  }, []);

  const clearAll = useCallback(() => {
    setAttachments([]);
    setError(null);
  }, []);

  return { attachments, error, addFiles, removeAttachment, clearAll };
}
