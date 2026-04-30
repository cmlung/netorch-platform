import { useCallback, useEffect, useRef } from "react";

interface UseChatAutoScrollOptions {
  messages: unknown[];
  streamingText: string;
  agentStreamingText: string;
  isLoading: boolean;
  agentProgress: unknown[];
}

const SCROLL_THRESHOLD = 80;

export function useChatAutoScroll({
  messages,
  streamingText,
  agentStreamingText,
  isLoading,
  agentProgress,
}: UseChatAutoScrollOptions) {
  const viewportElementRef = useRef<HTMLDivElement | null>(null);
  const detachScrollListenerRef = useRef<(() => void) | null>(null);
  const scrollRafRef = useRef<number>(0);
  const isNearBottomRef = useRef(true);

  const stickToBottom = useCallback(() => {
    isNearBottomRef.current = true;
  }, []);

  const viewportRef = useCallback((element: HTMLDivElement | null) => {
    if (viewportElementRef.current === element) return;

    detachScrollListenerRef.current?.();
    detachScrollListenerRef.current = null;
    viewportElementRef.current = element;

    if (!element) return;

    const onScroll = () => {
      const distanceFromBottom =
        element.scrollHeight - element.scrollTop - element.clientHeight;
      isNearBottomRef.current = distanceFromBottom < SCROLL_THRESHOLD;
    };

    onScroll();
    element.addEventListener("scroll", onScroll, { passive: true });
    detachScrollListenerRef.current = () => {
      element.removeEventListener("scroll", onScroll);
    };
  }, []);

  useEffect(() => {
    if (!isNearBottomRef.current) return;

    if (scrollRafRef.current) {
      cancelAnimationFrame(scrollRafRef.current);
    }

    scrollRafRef.current = requestAnimationFrame(() => {
      const element = viewportElementRef.current;
      if (element) {
        element.scrollTop = element.scrollHeight;
      }
    });

    return () => cancelAnimationFrame(scrollRafRef.current);
  }, [messages, streamingText, agentStreamingText, isLoading, agentProgress.length]);

  useEffect(() => {
    return () => {
      detachScrollListenerRef.current?.();
    };
  }, []);

  return {
    viewportRef,
    stickToBottom,
  };
}
