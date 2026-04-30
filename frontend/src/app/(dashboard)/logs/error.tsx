"use client";

import { useEffect } from "react";
import { Button } from "@/components/ui/button";
import { AlertCircle } from "lucide-react";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Logs page error:", error);
  }, [error]);

  return (
    <div className="flex flex-col items-center justify-center min-h-[400px] space-y-4">
      <AlertCircle className="h-12 w-12 text-destructive" />
      <h2 className="text-2xl font-bold">發生錯誤</h2>
      <p className="text-muted-foreground text-center max-w-md">
        {error.message || "載入 logs 頁面時發生未預期的錯誤"}
      </p>
      <Button onClick={reset}>重試</Button>
    </div>
  );
}
