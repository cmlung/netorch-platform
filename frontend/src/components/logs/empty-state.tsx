import { FileText } from "lucide-react";

export function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center py-12 text-center">
      <FileText className="h-12 w-12 text-muted-foreground mb-4" />
      <h3 className="text-lg font-semibold mb-2">沒有找到 Logs</h3>
      <p className="text-sm text-muted-foreground">
        嘗試調整篩選條件或重新整理頁面
      </p>
    </div>
  );
}
