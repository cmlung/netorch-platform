'use client';

import { use } from 'react';
import { ScriptEditor } from '@/components/scripts/ScriptEditor';

interface EditScriptPageProps {
  params: Promise<{ id: string }>;
}

export default function EditScriptPage({ params }: EditScriptPageProps) {
  const { id } = use(params);

  return (
    <div className="h-[calc(100dvh-7rem)]">
      <ScriptEditor scriptId={id} mode="edit" />
    </div>
  );
}
