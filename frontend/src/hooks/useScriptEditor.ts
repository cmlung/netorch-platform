import { useState, useCallback, useEffect } from 'react';
import { toast } from 'sonner';
import { Script, ScriptConflictError, ScriptVersion, UpdateScriptRequest } from '@/types/script';
import { scriptsApi } from '@/lib/api/scripts';
import { useNavigationGuard } from '@/hooks/useNavigationGuard';
import { showErrorToast } from '@/lib/toast-utils';

interface UseScriptEditorOptions {
  scriptId?: string;
  onSaveSuccess?: (script: Script) => void;
}

interface ScriptEditorState {
  script: Script | null;
  originalScript: Script | null;
  history: ScriptVersion[];
  isLoading: boolean;
  isSaving: boolean;
  isLoadingHistory: boolean;
  isDirty: boolean;
  error: string | null;
  versionConflict: {
    show: boolean;
    currentVersion?: number;
    currentData?: Script;
  };
}

export function useScriptEditor({ scriptId, onSaveSuccess }: UseScriptEditorOptions = {}) {
  const [state, setState] = useState<ScriptEditorState>({
    script: null,
    originalScript: null,
    history: [],
    isLoading: false,
    isSaving: false,
    isLoadingHistory: false,
    isDirty: false,
    error: null,
    versionConflict: { show: false },
  });

  // Track form values separately for dirty checking
  const [formValues, setFormValues] = useState<{
    name: string;
    description: string;
    content: string;
    tags: string[];
    change_message: string;
  }>({
    name: '',
    description: '',
    content: '',
    tags: [],
    change_message: '',
  });

  const { navigateWithGuard } = useNavigationGuard({
    isDirty: state.isDirty,
  });

  // Load script by ID
  const loadScript = useCallback(async (id: string) => {
    setState(prev => ({ ...prev, isLoading: true, error: null }));
    try {
      const script = await scriptsApi.get(id);
      setState(prev => ({
        ...prev,
        script,
        originalScript: script,
        isLoading: false,
        isDirty: false,
      }));
      setFormValues({
        name: script.name,
        description: script.description || '',
        content: script.content,
        tags: script.tags,
        change_message: '',
      });
      return script;
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to load script';
      setState(prev => ({ ...prev, isLoading: false, error: message }));
      toast.error(message);
      return null;
    }
  }, []);

  // Load history
  const loadHistory = useCallback(async (id: string) => {
    setState(prev => ({ ...prev, isLoadingHistory: true }));
    try {
      const history = await scriptsApi.getHistory(id);
      setState(prev => ({ ...prev, history, isLoadingHistory: false }));
      return history;
    } catch (error) {
      console.error('Failed to load history:', error);
      setState(prev => ({ ...prev, isLoadingHistory: false }));
      return [];
    }
  }, []);

  // Update form values and check dirty state
  const updateFormValue = useCallback(<K extends keyof typeof formValues>(
    key: K,
    value: typeof formValues[K]
  ) => {
    setFormValues(prev => {
      const newValues = { ...prev, [key]: value };

      // Check if dirty
      const original = state.originalScript;
      if (original) {
        const isDirty =
          newValues.name !== original.name ||
          newValues.description !== (original.description || '') ||
          newValues.content !== original.content ||
          JSON.stringify(newValues.tags) !== JSON.stringify(original.tags);

        setState(s => ({ ...s, isDirty }));
      }

      return newValues;
    });
  }, [state.originalScript]);

  // Save script with optimistic locking
  const saveScript = useCallback(async (overrideExpectedVersion?: number) => {
    const script = state.script;
    if (!script) return null;

    setState(prev => ({ ...prev, isSaving: true }));

    try {
      const updateData: UpdateScriptRequest = {
        name: formValues.name,
        description: formValues.description || undefined,
        content: formValues.content,
        tags: formValues.tags,
        change_message: formValues.change_message || undefined,
        expected_version: overrideExpectedVersion ?? script.version,
      };

      const updatedScript = await scriptsApi.update(script.id, updateData);

      setState(prev => ({
        ...prev,
        script: updatedScript,
        originalScript: updatedScript,
        isSaving: false,
        isDirty: false,
        versionConflict: { show: false },
      }));

      setFormValues(prev => ({
        ...prev,
        change_message: '', // Clear commit message after save
      }));

      toast.success('Script saved successfully');
      onSaveSuccess?.(updatedScript);

      // Refresh history
      loadHistory(script.id);

      return updatedScript;
    } catch (error) {
      setState(prev => ({ ...prev, isSaving: false }));

      if (error instanceof ScriptConflictError) {
        setState(prev => ({
          ...prev,
          versionConflict: {
            show: true,
            currentVersion: error.details.current_version,
            currentData: error.details.current_data,
          },
        }));
        toast.error('Conflict: This script was modified by someone else');
        return null;
      }

      showErrorToast(error, 'Failed to save script');
      return null;
    }
  }, [state.script, formValues, onSaveSuccess, loadHistory]);

  // Handle conflict resolution - take theirs
  const resolveConflictTakeTheirs = useCallback(() => {
    const conflictData = state.versionConflict.currentData;
    if (!conflictData) return;

    setState(prev => ({
      ...prev,
      script: conflictData,
      originalScript: conflictData,
      isDirty: false,
      versionConflict: { show: false },
    }));

    setFormValues({
      name: conflictData.name,
      description: conflictData.description || '',
      content: conflictData.content,
      tags: conflictData.tags,
      change_message: '',
    });

    toast.info('Loaded the latest version from server');
  }, [state.versionConflict.currentData]);

  // Handle conflict resolution - force save (merge)
  const resolveConflictForceSave = useCallback(async () => {
    const conflictData = state.versionConflict.currentData;
    if (!conflictData) return null;

    setState(prev => ({
      ...prev,
      versionConflict: { show: false },
    }));

    return saveScript(conflictData.version);
  }, [state.versionConflict.currentData, saveScript]);

  // Dismiss conflict dialog
  const dismissConflict = useCallback(() => {
    setState(prev => ({ ...prev, versionConflict: { show: false } }));
  }, []);

  // Rollback to version
  const rollbackToVersion = useCallback(async (version: ScriptVersion) => {
    const script = state.script;
    if (!script) return null;

    setState(prev => ({ ...prev, isSaving: true }));

    try {
      const updatedScript = await scriptsApi.rollback(script.id, version.version_number);

      setState(prev => ({
        ...prev,
        script: updatedScript,
        originalScript: updatedScript,
        isSaving: false,
        isDirty: false,
      }));

      setFormValues({
        name: updatedScript.name,
        description: updatedScript.description || '',
        content: updatedScript.content,
        tags: updatedScript.tags,
        change_message: '',
      });

      toast.success(`Rolled back to version ${version.version_number}`);

      // Refresh history
      loadHistory(script.id);

      return updatedScript;
    } catch (error) {
      setState(prev => ({ ...prev, isSaving: false }));
      const message = error instanceof Error ? error.message : 'Rollback failed';
      toast.error(message);
      return null;
    }
  }, [state.script, loadHistory]);

  // Initial load
  useEffect(() => {
    if (scriptId) {
      loadScript(scriptId);
      loadHistory(scriptId);
    }
  }, [scriptId, loadScript, loadHistory]);

  return {
    // State
    script: state.script,
    history: state.history,
    isLoading: state.isLoading,
    isSaving: state.isSaving,
    isLoadingHistory: state.isLoadingHistory,
    isDirty: state.isDirty,
    error: state.error,
    versionConflict: state.versionConflict,
    formValues,

    // Actions
    loadScript,
    loadHistory,
    updateFormValue,
    saveScript,
    rollbackToVersion,
    resolveConflictTakeTheirs,
    resolveConflictForceSave,
    dismissConflict,
    navigateWithGuard,
  };
}
