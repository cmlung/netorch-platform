'use client';

import { useRouter } from 'next/navigation';
import { formatDistanceToNow } from 'date-fns';
import {
  ArrowLeft,
  Save,
  History,
  FileCode2,
  Code,
  Clock,
  User,
  Loader2,
} from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { CodeEditor } from '@/components/editor/CodeEditor';
import { VersionHistoryDialog } from '@/components/common/VersionHistoryDialog';
import { ScriptVariableReference } from '@/components/scripts/ScriptVariableReference';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { SCRIPT_TEMPLATES, TEMPLATE_OPTIONS } from '@/lib/script-templates';
import { useScriptEditor } from '@/hooks/useScriptEditor';
import { ScriptVersion } from '@/types/script';
import { cn } from '@/lib/utils';
import { useState } from 'react';

interface ScriptEditorProps {
  scriptId?: string;
  mode: 'create' | 'edit';
}

const SCRIPT_TYPE_STYLES: Record<string, { bg: string; border: string; text: string; label: string }> = {
  python: {
    bg: 'bg-green-500/10',
    border: 'border-green-500/30',
    text: 'text-green-500',
    label: 'Python',
  },
  ansible: {
    bg: 'bg-blue-500/10',
    border: 'border-blue-500/30',
    text: 'text-blue-500',
    label: 'Ansible',
  },
  ios_command: {
    bg: 'bg-orange-500/10',
    border: 'border-orange-500/30',
    text: 'text-orange-500',
    label: 'IOS Command',
  },
};

export function ScriptEditor({ scriptId, mode }: ScriptEditorProps) {
  const router = useRouter();
  const [historyOpen, setHistoryOpen] = useState(false);

  const {
    script,
    history,
    isLoading,
    isSaving,
    isLoadingHistory,
    isDirty,
    versionConflict,
    formValues,
    updateFormValue,
    saveScript,
    rollbackToVersion,
    resolveConflictTakeTheirs,
    resolveConflictForceSave,
    dismissConflict,
    navigateWithGuard,
  } = useScriptEditor({
    scriptId,
    onSaveSuccess: () => {
      // Optionally navigate away or refresh
    },
  });

  const handleBack = () => {
    navigateWithGuard(() => router.push('/scripts'));
  };

  const handleSave = async () => {
    await saveScript();
  };

  const handleRollback = async (version: ScriptVersion) => {
    await rollbackToVersion(version);
    setHistoryOpen(false);
  };

  const handleTemplateSelect = (value: string) => {
    const [type, key] = value.split('-');
    // @ts-expect-error - SCRIPT_TEMPLATES type is complex
    const template = SCRIPT_TEMPLATES[type]?.[key];
    if (template) {
      updateFormValue('content', template);
    }
  };

  const editorLanguage = script?.script_type === 'ansible'
    ? 'yaml'
    : script?.script_type === 'ios_command'
      ? 'plaintext'
      : 'python';

  const typeStyle = SCRIPT_TYPE_STYLES[script?.script_type || 'python'];

  if (isLoading) {
    return (
      <div className="flex h-full min-h-[60vh] items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-4">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
          <p className="text-muted-foreground">Loading script...</p>
        </div>
      </div>
    );
  }

  if (mode === 'edit' && !script) {
    return (
      <div className="flex h-full min-h-[60vh] items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-4">
          <FileCode2 className="h-12 w-12 text-muted-foreground" />
          <p className="text-muted-foreground">Script not found</p>
          <Button variant="outline" onClick={() => router.push('/scripts')}>
            Back to Scripts
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col bg-background">
      {/* Header Toolbar */}
      <header className="flex items-center justify-between px-6 py-3 bg-card border-b">
        <div className="flex items-center gap-4">
          <Button variant="outline" size="sm" onClick={handleBack}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back
          </Button>

          <Input
            value={formValues.name}
            onChange={(e) => updateFormValue('name', e.target.value)}
            className="w-64 text-lg font-semibold bg-transparent border-transparent hover:border-border focus:border-primary focus:bg-secondary"
            placeholder="Script name..."
          />

          {script && (
            <Badge
              variant="outline"
              className={cn(
                'flex items-center gap-1.5 px-3 py-1',
                typeStyle.bg,
                typeStyle.border,
                typeStyle.text
              )}
            >
              <Code className="h-3 w-3" />
              {typeStyle.label}
            </Badge>
          )}
        </div>

        <div className="flex items-center gap-2">
          {/* Template Selector */}
          {script && (
            <Select onValueChange={handleTemplateSelect}>
              <SelectTrigger className="w-[140px]">
                <SelectValue placeholder="Template..." />
              </SelectTrigger>
              <SelectContent>
                {TEMPLATE_OPTIONS
                  .filter(opt => opt.type === script.script_type)
                  .map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
          )}

          {/* Variables Reference */}
          {script && (
            <ScriptVariableReference scriptType={script.script_type} />
          )}

          {/* History Button */}
          {script && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setHistoryOpen(true)}
            >
              <History className="mr-2 h-4 w-4" />
              History
            </Button>
          )}

          {/* Save Button */}
          <Button
            onClick={handleSave}
            disabled={isSaving || !isDirty}
            className="relative"
          >
            {isSaving ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Save className="mr-2 h-4 w-4" />
            )}
            {isDirty ? 'Save' : 'Saved'}
          </Button>
        </div>
      </header>

      {/* Tab Bar */}
      <div className="flex items-center px-6 bg-card border-b">
        <div
          className={cn(
            'flex items-center gap-2 px-4 py-3 border-b-2',
            'text-foreground border-primary bg-secondary'
          )}
        >
          <span
            className={cn(
              'w-2 h-2 rounded-full',
              isDirty ? 'bg-amber-500' : 'bg-green-500'
            )}
          />
          <span className="text-sm font-medium">
            {formValues.name || 'Untitled'}
            {script?.file_extension || '.py'}
          </span>
        </div>
      </div>

      {/* Editor */}
      <div className="flex-1 overflow-hidden">
        <CodeEditor
          value={formValues.content}
          onChange={(value) => updateFormValue('content', value || '')}
          language={editorLanguage}
          readOnly={false}
        />
      </div>

      {/* Footer */}
      <footer className="flex items-center justify-between px-6 py-2.5 bg-card border-t text-xs text-muted-foreground">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <span>Tags:</span>
            {formValues.tags.length > 0 ? (
              formValues.tags.map((tag, i) => (
                <Badge key={i} variant="secondary" className="text-xs">
                  {tag}
                </Badge>
              ))
            ) : (
              <span className="text-muted-foreground/60">No tags</span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-6">
          {script?.creator && (
            <div className="flex items-center gap-1.5">
              <User className="h-3.5 w-3.5" />
              <span>
                Created by{' '}
                <strong className="text-foreground">{script.creator.username}</strong>
              </span>
            </div>
          )}

          {script && (
            <div className="flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5" />
              <span>
                Updated{' '}
                <strong className="text-foreground">
                  {formatDistanceToNow(new Date(script.updated_at), { addSuffix: true })}
                </strong>
              </span>
            </div>
          )}

          <div className="flex items-center gap-1.5">
            <span
              className={cn(
                'w-2 h-2 rounded-full',
                isDirty ? 'bg-amber-500' : 'bg-green-500'
              )}
            />
            <span>{isDirty ? 'Unsaved' : 'Saved'}</span>
          </div>
        </div>
      </footer>

      {/* Version History Dialog */}
      {script && (
        <VersionHistoryDialog
          open={historyOpen}
          onOpenChange={setHistoryOpen}
          showTrigger={false}
          versions={history}
          currentVersion={script.version}
          onRollback={handleRollback}
          isLoading={isLoadingHistory || isSaving}
          title="Version History"
        />
      )}

      {/* Version Conflict Dialog */}
      <AlertDialog open={versionConflict.show} onOpenChange={dismissConflict}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Version Conflict</AlertDialogTitle>
            <AlertDialogDescription>
              This script was modified by someone else (v{versionConflict.currentVersion}).
              You have two options:
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="space-y-2 text-sm text-muted-foreground">
            <p><strong>Take theirs:</strong> Discard your changes and load the latest version.</p>
            <p><strong>Force save:</strong> Overwrite their changes with yours (creates a new version).</p>
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={resolveConflictTakeTheirs}
              className="bg-secondary text-foreground hover:bg-secondary/80"
            >
              Take Theirs
            </AlertDialogAction>
            <AlertDialogAction onClick={resolveConflictForceSave}>
              Force Save
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
