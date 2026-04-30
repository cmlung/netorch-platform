'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { toast } from 'sonner';
import {
  ArrowLeft,
  Save,
  Code,
  Loader2,
} from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Textarea } from '@/components/ui/textarea';
import { CodeEditor } from '@/components/editor/CodeEditor';
import { ScriptVariableReference } from '@/components/scripts/ScriptVariableReference';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Label } from '@/components/ui/label';
import { SCRIPT_TEMPLATES, TEMPLATE_OPTIONS } from '@/lib/script-templates';
import { scriptsApi } from '@/lib/api/scripts';
import { showErrorToast } from '@/lib/toast-utils';
import { cn } from '@/lib/utils';
import { useNavigationGuard } from '@/hooks/useNavigationGuard';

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

export default function NewScriptPage() {
  const router = useRouter();
  const [isSaving, setIsSaving] = useState(false);

  const [formValues, setFormValues] = useState({
    name: '',
    description: '',
    script_type: 'python' as 'python' | 'ansible' | 'ios_command',
    content: '',
    tags: '',
  });
  const isDirty = !!(formValues.name || formValues.content);
  const { navigateWithGuard, disableGuard } = useNavigationGuard({ isDirty });

  const updateValue = <K extends keyof typeof formValues>(
    key: K,
    value: typeof formValues[K]
  ) => {
    setFormValues(prev => ({ ...prev, [key]: value }));
  };

  const handleBack = () => {
    navigateWithGuard(() => router.push('/scripts'));
  };

  const handleSave = async () => {
    if (!formValues.name.trim()) {
      toast.error('Script name is required');
      return;
    }
    if (!formValues.content.trim()) {
      toast.error('Script content is required');
      return;
    }

    setIsSaving(true);

    try {
      const tags = formValues.tags
        ? formValues.tags.split(',').map(t => t.trim()).filter(Boolean)
        : [];

      const fileExtension =
        formValues.script_type === 'python'
          ? '.py'
          : formValues.script_type === 'ansible'
            ? '.yml'
            : '.conf';  // IOS Command uses .conf (industry standard)

      const script = await scriptsApi.create({
        name: formValues.name,
        description: formValues.description || undefined,
        script_type: formValues.script_type,
        content: formValues.content,
        file_extension: fileExtension,
        tags,
        is_public: true,
      });

      toast.success('Script created successfully');
      disableGuard();
      router.push(`/scripts/${script.id}/edit`);
    } catch (error: unknown) {
      showErrorToast(error, 'Failed to create script');
    } finally {
      setIsSaving(false);
    }
  };

  const handleTemplateSelect = (value: string) => {
    const [type, key] = value.split('-');
    // @ts-expect-error - SCRIPT_TEMPLATES type is complex
    const template = SCRIPT_TEMPLATES[type]?.[key];
    if (template) {
      updateValue('content', template);
    }
  };

  const editorLanguage =
    formValues.script_type === 'ansible'
      ? 'yaml'
      : formValues.script_type === 'ios_command'
        ? 'plaintext'
        : 'python';

  const typeStyle = SCRIPT_TYPE_STYLES[formValues.script_type];

  return (
    <div className="flex h-[calc(100dvh-7rem)] flex-col bg-background">
      {/* Header Toolbar */}
      <header className="flex items-center justify-between px-6 py-3 bg-card border-b">
        <div className="flex items-center gap-4">
          <Button variant="outline" size="sm" onClick={handleBack}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back
          </Button>

          <Input
            value={formValues.name}
            onChange={(e) => updateValue('name', e.target.value)}
            className="w-64 text-lg font-semibold bg-transparent border-transparent hover:border-border focus:border-primary focus:bg-secondary"
            placeholder="Script name..."
          />

          <Select
            value={formValues.script_type}
            onValueChange={(value: 'python' | 'ansible' | 'ios_command') =>
              updateValue('script_type', value)
            }
          >
            <SelectTrigger className="w-[160px]">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="python">Python Script</SelectItem>
              <SelectItem value="ansible">Ansible Playbook</SelectItem>
              <SelectItem value="ios_command">IOS Command</SelectItem>
            </SelectContent>
          </Select>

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
        </div>

        <div className="flex items-center gap-2">
          {/* Template Selector */}
          <Select onValueChange={handleTemplateSelect}>
            <SelectTrigger className="w-[140px]">
              <SelectValue placeholder="Template..." />
            </SelectTrigger>
            <SelectContent>
              {TEMPLATE_OPTIONS
                .filter(opt => opt.type === formValues.script_type)
                .map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
            </SelectContent>
          </Select>

          {/* Variables Reference */}
          <ScriptVariableReference scriptType={formValues.script_type} />

          {/* Save Button */}
          <Button
            onClick={handleSave}
            disabled={isSaving || !isDirty}
          >
            {isSaving ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Save className="mr-2 h-4 w-4" />
            )}
            Create
          </Button>
        </div>
      </header>

      {/* Metadata Bar */}
      <div className="px-6 py-3 bg-card/50 border-b space-y-3">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <Label htmlFor="description" className="text-xs text-muted-foreground">
              Description
            </Label>
            <Textarea
              id="description"
              value={formValues.description}
              onChange={(e) => updateValue('description', e.target.value)}
              placeholder="Brief description of what this script does..."
              className="mt-1 h-16 resize-none"
            />
          </div>
          <div>
            <Label htmlFor="tags" className="text-xs text-muted-foreground">
              Tags (comma separated)
            </Label>
            <Input
              id="tags"
              value={formValues.tags}
              onChange={(e) => updateValue('tags', e.target.value)}
              placeholder="backup, cisco, daily"
              className="mt-1"
            />
          </div>
        </div>
      </div>

      {/* Tab Bar */}
      <div className="flex items-center px-6 bg-card border-b">
        <div
          className={cn(
            'flex items-center gap-2 px-4 py-3 border-b-2',
            'text-foreground border-primary bg-secondary'
          )}
        >
          <span className="w-2 h-2 rounded-full bg-amber-500" />
          <span className="text-sm font-medium">
            {formValues.name || 'Untitled'}
            {formValues.script_type === 'python' ? '.py' : formValues.script_type === 'ansible' ? '.yml' : '.conf'}
          </span>
        </div>
      </div>

      {/* Editor */}
      <div className="flex-1 overflow-hidden">
        <CodeEditor
          value={formValues.content}
          onChange={(value) => updateValue('content', value || '')}
          language={editorLanguage}
          readOnly={false}
        />
      </div>

      {/* Footer */}
      <footer className="flex items-center justify-between px-6 py-2.5 bg-card border-t text-xs text-muted-foreground">
        <div className="flex items-center gap-4">
          <span className="text-muted-foreground/60">New script</span>
        </div>

        <div className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-amber-500" />
          <span>Unsaved</span>
        </div>
      </footer>
    </div>
  );
}
