import { useState, useRef } from "react";
import { toast } from "sonner";
import { Upload, X } from "lucide-react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { scriptsApi } from "@/lib/api/scripts";
import { showErrorToast } from "@/lib/toast-utils";

interface ScriptUploadDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSuccess: () => void;
}

export function ScriptUploadDialog({
  open,
  onOpenChange,
  onSuccess,
}: ScriptUploadDialogProps) {
  const [isUploading, setIsUploading] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;

    try {
      setIsUploading(true);
      
      // Determine script type based on extension
      const fileName = selectedFile.name.toLowerCase();
      let scriptType = "python";
      if (fileName.endsWith(".yml") || fileName.endsWith(".yaml")) {
        scriptType = "ansible";
      } else if (
        fileName.endsWith(".ios") ||
        fileName.endsWith(".conf") ||
        fileName.endsWith(".cfg") ||
        fileName.endsWith(".txt")
      ) {
        scriptType = "ios_command";
      }
      
      await scriptsApi.upload(selectedFile, scriptType);
      toast.success("Script uploaded successfully");
      onSuccess();
      onOpenChange(false);
      setSelectedFile(null);
    } catch (error) {
      console.error("Failed to upload script:", error);
      showErrorToast(error, "Failed to upload script");
    } finally {
      setIsUploading(false);
    }
  };

  const clearFile = () => {
    setSelectedFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Upload Script</DialogTitle>
          <DialogDescription>
            Upload a Python script (.py), Ansible Playbook (.yml, .yaml), or IOS command script (.ios, .conf, .cfg, .txt).
          </DialogDescription>
        </DialogHeader>

        <div className="grid w-full max-w-sm items-center gap-1.5">
          <Label htmlFor="script-file">Script File</Label>
          {!selectedFile ? (
            <div className="flex items-center gap-2">
              <Input
                ref={fileInputRef}
                id="script-file"
                type="file"
                accept=".py,.yml,.yaml,.ios,.conf,.cfg,.txt"
                onChange={handleFileChange}
              />
            </div>
          ) : (
            <div className="flex items-center justify-between p-3 border rounded-md bg-muted/50">
              <div className="flex items-center gap-2 truncate">
                <Upload className="h-4 w-4 text-muted-foreground" />
                <span className="text-sm font-medium truncate">
                  {selectedFile.name}
                </span>
                <span className="text-xs text-muted-foreground">
                  ({(selectedFile.size / 1024).toFixed(1)} KB)
                </span>
              </div>
              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8"
                onClick={clearFile}
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={isUploading}
          >
            Cancel
          </Button>
          <Button
            onClick={handleUpload}
            disabled={!selectedFile || isUploading}
          >
            {isUploading ? "Uploading..." : "Upload"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
