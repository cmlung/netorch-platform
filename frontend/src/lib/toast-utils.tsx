import { toast } from "sonner";
import { handleApiError } from "@/lib/api";
import { Copy } from "lucide-react";
import { getScriptValidationToastContent } from "@/lib/script-validation-toast";

export const showErrorToast = (error: unknown, title: string = "發生錯誤") => {
  const scriptValidationToast = getScriptValidationToastContent(error);
  if (scriptValidationToast) {
    toast.error(scriptValidationToast.title, {
      description: (
        <div className="flex flex-col gap-2">
          {scriptValidationToast.descriptionLines.map((line, index) => (
            <p key={index}>{line}</p>
          ))}
        </div>
      ),
      duration: 5000,
    });
    return;
  }

  const { message, requestId } = handleApiError(error);

  toast.error(title, {
    description: (
      <div className="flex flex-col gap-2">
        <p>{message}</p>
        {requestId && (
          <div className="flex items-center gap-2 text-xs text-muted-foreground font-mono bg-muted/50 p-1 rounded">
            <span>Req ID: {requestId}</span>
            <button
              onClick={(e) => {
                e.stopPropagation();
                navigator.clipboard.writeText(requestId);
                toast.success("Request ID Copied!");
              }}
              className="hover:text-foreground transition-colors"
              title="Copy Request ID"
            >
              <Copy className="h-3 w-3" />
            </button>
          </div>
        )}
      </div>
    ),
    duration: 5000,
  });
};

export const showSuccessToast = (message: string, title?: string) => {
  toast.success(title || "成功", {
    description: message,
    duration: 3000,
  });
};
