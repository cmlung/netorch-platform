import { useCallback, useEffect, useRef } from 'react';

interface UseNavigationGuardOptions {
  isDirty: boolean;
  message?: string;
}

const DEFAULT_MESSAGE = 'You have unsaved changes. Are you sure you want to leave?';

export function useNavigationGuard({ isDirty, message = DEFAULT_MESSAGE }: UseNavigationGuardOptions) {
  const disabledRef = useRef(false);

  const confirmNavigation = useCallback(() => {
    if (disabledRef.current || !isDirty) {
      return true;
    }
    return window.confirm(message);
  }, [isDirty, message]);

  const navigateWithGuard = useCallback((navigate: () => void) => {
    if (confirmNavigation()) {
      navigate();
    }
  }, [confirmNavigation]);

  // Temporarily disables the guard (e.g., after a successful save before navigation).
  // Automatically re-enables when isDirty becomes true again so a new edit
  // session is still protected.
  const disableGuard = useCallback(() => {
    disabledRef.current = true;
  }, []);

  // Re-enable the guard when the form becomes dirty again after a save cycle.
  useEffect(() => {
    if (isDirty) {
      disabledRef.current = false;
    }
  }, [isDirty]);

  useEffect(() => {
    if (!isDirty) {
      return;
    }

    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      if (disabledRef.current) return;
      event.preventDefault();
      event.returnValue = '';
    };

    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => {
      window.removeEventListener('beforeunload', handleBeforeUnload);
    };
  }, [isDirty]);

  useEffect(() => {
    if (!isDirty) {
      return;
    }

    const handlePopState = () => {
      if (!confirmNavigation()) {
        window.history.pushState(null, '', window.location.href);
      }
    };

    window.history.pushState(null, '', window.location.href);
    window.addEventListener('popstate', handlePopState);
    return () => {
      window.removeEventListener('popstate', handlePopState);
    };
  }, [confirmNavigation, isDirty]);

  return {
    navigateWithGuard,
    disableGuard,
  };
}
