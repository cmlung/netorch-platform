"use client";

import { useState, useCallback, useRef } from "react";
import {
  aiApi,
  type ChatRequest,
  type StreamCompleteData,
} from "@/lib/api/ai";

export function useStreamingChat() {
  const [streamingText, setStreamingText] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastComplete, setLastComplete] = useState<StreamCompleteData | null>(null);

  const controllerRef = useRef<AbortController | null>(null);
  // Use ref to accumulate text for the final result, avoiding stale closures
  const accumulatedTextRef = useRef("");

  const sendMessage = useCallback(
    async (request: ChatRequest): Promise<{ text: string; meta: StreamCompleteData } | null> => {
      setStreamingText("");
      setIsStreaming(true);
      setError(null);
      setLastComplete(null);
      accumulatedTextRef.current = "";

      controllerRef.current = new AbortController();

      try {
        let completeMeta: StreamCompleteData | null = null;

        for await (const event of aiApi.chatStream(
          request,
          controllerRef.current.signal,
        )) {
          switch (event.event) {
            case "text_delta":
              accumulatedTextRef.current += event.data.text;
              setStreamingText(accumulatedTextRef.current);
              break;
            case "message_complete":
              completeMeta = event.data;
              setLastComplete(event.data);
              break;
            case "error":
              throw new Error(event.data.message);
          }
        }

        if (completeMeta) {
          return { text: accumulatedTextRef.current, meta: completeMeta };
        }

        return null;
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          accumulatedTextRef.current = "";
          setStreamingText("");
          return null;
        }
        const msg = err instanceof Error ? err.message : "Unknown error";
        setError(msg);
        throw err;
      } finally {
        setIsStreaming(false);
        controllerRef.current = null;
      }
    },
    [],
  );

  const cancel = useCallback(() => {
    controllerRef.current?.abort();
  }, []);

  const getPartialText = useCallback(() => accumulatedTextRef.current, []);

  const reset = useCallback(() => {
    setStreamingText("");
    setIsStreaming(false);
    setError(null);
    setLastComplete(null);
    accumulatedTextRef.current = "";
  }, []);

  return {
    streamingText,
    isStreaming,
    error,
    lastComplete,
    sendMessage,
    cancel,
    getPartialText,
    reset,
  };
}
