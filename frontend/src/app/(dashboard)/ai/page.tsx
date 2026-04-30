"use client";

import { AIChat } from "@/components/ai";

export default function AIAssistantPage() {
  return (
    <div className="flex flex-col h-[calc(100vh-4rem-3rem)]">
      <div className="mb-4 flex-shrink-0">
        <h1 className="text-2xl font-bold">AI Assistant</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Intelligent network troubleshooting and configuration analysis
        </p>
      </div>

      <AIChat />
    </div>
  );
}
