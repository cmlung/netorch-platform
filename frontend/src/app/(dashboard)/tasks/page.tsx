"use client";

import { useState, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { TaskList } from "@/components/tasks/TaskList";
import { TaskForm } from "@/components/tasks/TaskForm";
import { TaskExecutor } from "@/components/tasks/TaskExecutor";
import { TaskDetail } from "@/components/tasks/TaskDetail";
import type { Task } from "@/types/task";

export default function TasksPage() {
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [isCreateDialogOpen, setIsCreateDialogOpen] = useState(false);
  const [isEditDialogOpen, setIsEditDialogOpen] = useState(false);
  const [isViewDialogOpen, setIsViewDialogOpen] = useState(false);
  const [isExecuteDialogOpen, setIsExecuteDialogOpen] = useState(false);

  const [initialDetailTab, setInitialDetailTab] = useState<string>("details");

  const searchParams = useSearchParams();
  const [initialScriptId, setInitialScriptId] = useState<string | undefined>(
    undefined
  );

  useEffect(() => {
    const create = searchParams.get("create");
    const scriptId = searchParams.get("script_id");

    if (create === "true") {
      if (scriptId) {
        setInitialScriptId(scriptId);
      }
      setIsCreateDialogOpen(true);
    }
  }, [searchParams]);

  const handleCreateTask = () => {
    setSelectedTask(null);
    setInitialScriptId(undefined);
    setIsCreateDialogOpen(true);
  };

  const handleEditTask = (task: Task) => {
    setSelectedTask(task);
    setIsEditDialogOpen(true);
  };

  const handleViewTask = (task: Task) => {
    setSelectedTask(task);
    setInitialDetailTab("details");
    setIsViewDialogOpen(true);
  };

  const handleScheduleTask = (task: Task) => {
    setSelectedTask(task);
    setInitialDetailTab("schedules");
    setIsViewDialogOpen(true);
  };

  const handleExecuteTask = (task: Task) => {
    setSelectedTask(task);
    setIsExecuteDialogOpen(true);
  };

  return (
    <div className="container py-8">
      <div className="mb-8">
        <h1 className="text-3xl font-bold">Tasks</h1>
        <p className="text-muted-foreground mt-2">Manage automation tasks</p>
      </div>

      <TaskList
        onCreateTask={handleCreateTask}
        onEditTask={handleEditTask}
        onViewTask={handleViewTask}
        onExecuteTask={handleExecuteTask}
        onScheduleTask={handleScheduleTask}
      />

      {/* Create Task Dialog */}
      <TaskForm
        open={isCreateDialogOpen}
        onClose={() => {
          setIsCreateDialogOpen(false);
          setInitialScriptId(undefined);
        }}
        mode="create"
        initialScriptId={initialScriptId}
      />

      {/* Edit Task Dialog */}
      <TaskForm
        open={isEditDialogOpen}
        onClose={() => setIsEditDialogOpen(false)}
        task={selectedTask}
        mode="edit"
      />

      {/* Execute Task Dialog */}
      <TaskExecutor
        open={isExecuteDialogOpen}
        onClose={() => setIsExecuteDialogOpen(false)}
        task={selectedTask}
      />

      {/* View Task Dialog */}
      <TaskDetail
        open={isViewDialogOpen}
        onClose={() => setIsViewDialogOpen(false)}
        task={selectedTask}
        initialTab={initialDetailTab}
      />
    </div>
  );
}
