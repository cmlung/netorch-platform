import React, { useState, useEffect, useCallback } from 'react';
import { format } from 'date-fns';
import { Plus, Trash2, Edit } from 'lucide-react';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { toast } from 'sonner';
import { schedulesApi } from '@/lib/api/schedules';
import { Schedule } from '@/types/schedule';
import { VisualScheduleBuilder } from './VisualScheduleBuilder';
import cronstrue from 'cronstrue';
import { usePermissions } from "@/hooks/usePermissions";

interface ScheduleListProps {
  taskId: string;
}

export function ScheduleList({ taskId }: ScheduleListProps) {
  const { can } = usePermissions();
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [editingSchedule, setEditingSchedule] = useState<Schedule | null>(null);
  
  // Form state
  const [name, setName] = useState('');
  const [cronExpression, setCronExpression] = useState('0 0 * * *');
  const [isActive, setIsActive] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const fetchSchedules = useCallback(async () => {
    try {
      setIsLoading(true);
      const data = await schedulesApi.list(taskId);
      setSchedules(data);
    } catch (error) {
      console.error('Failed to fetch schedules:', error);
      toast.error('Failed to load schedules');
    } finally {
      setIsLoading(false);
    }
  }, [taskId]);

  useEffect(() => {
    if (taskId) {
      fetchSchedules();
    }
  }, [taskId, fetchSchedules]);

  const handleOpenDialog = (schedule?: Schedule) => {
    if (schedule) {
      setEditingSchedule(schedule);
      setName(schedule.name);
      setCronExpression(schedule.cron_expression);
      setIsActive(schedule.is_active);
    } else {
      setEditingSchedule(null);
      setName('');
      setCronExpression('0 0 * * *');
      setIsActive(true);
    }
    setIsDialogOpen(true);
  };

  const handleSubmit = async () => {
    if (!name || !cronExpression) {
      toast.error('Name and schedule are required');
      return;
    }

    try {
      setIsSubmitting(true);
      if (editingSchedule) {
        await schedulesApi.update(editingSchedule.id, {
          name,
          cron_expression: cronExpression,
          is_active: isActive,
        });
        toast.success('Schedule updated');
      } else {
        await schedulesApi.create({
          task_id: taskId,
          name,
          cron_expression: cronExpression,
          is_active: isActive,
        });
        toast.success('Schedule created');
      }
      setIsDialogOpen(false);
      fetchSchedules();
    } catch (error) {
      console.error('Failed to save schedule:', error);
      toast.error('Failed to save schedule');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Are you sure you want to delete this schedule?')) return;
    try {
      await schedulesApi.delete(id);
      toast.success('Schedule deleted');
      fetchSchedules();
    } catch (error) {
      console.error('Failed to delete schedule:', error);
      toast.error('Failed to delete schedule');
    }
  };

  const handleToggleActive = async (schedule: Schedule) => {
    try {
      await schedulesApi.update(schedule.id, {
        is_active: !schedule.is_active,
      });
      fetchSchedules();
      toast.success(`Schedule ${!schedule.is_active ? 'enabled' : 'disabled'}`);
    } catch (error) {
      console.error('Failed to toggle schedule:', error);
      toast.error('Failed to update schedule status');
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h3 className="text-lg font-semibold">Automated Schedules</h3>
        {can("schedule", "create") && (
          <Button onClick={() => handleOpenDialog()} size="sm">
            <Plus className="mr-2 h-4 w-4" />
            Add Schedule
          </Button>
        )}
      </div>

      <div className="border rounded-md">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Status</TableHead>
              <TableHead>Name</TableHead>
              <TableHead>Frequency</TableHead>
              <TableHead>Next Run</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={5} className="text-center py-8">
                  Loading...
                </TableCell>
              </TableRow>
            ) : schedules.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5} className="text-center py-8 text-muted-foreground">
                  No schedules configured
                </TableCell>
              </TableRow>
            ) : (
              schedules.map((schedule) => (
                <TableRow key={schedule.id}>
                  <TableCell>
                    <Switch
                      checked={schedule.is_active}
                      onCheckedChange={() => handleToggleActive(schedule)}
                    />
                  </TableCell>
                  <TableCell className="font-medium">{schedule.name}</TableCell>
                  <TableCell>
                    <div className="flex flex-col">
                      <span className="font-mono text-xs bg-muted px-1 py-0.5 rounded w-fit mb-1">
                        {schedule.cron_expression}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {tryCronToString(schedule.cron_expression)}
                      </span>
                    </div>
                  </TableCell>
                  <TableCell>
                    {schedule.next_run_at ? (
                      <div className="flex flex-col">
                        <span>{format(new Date(schedule.next_run_at), 'MMM d, HH:mm')}</span>
                        <span className="text-xs text-muted-foreground">
                          {schedule.last_run_at 
                            ? `Last: ${format(new Date(schedule.last_run_at), 'MMM d, HH:mm')}`
                            : 'Never run'}
                        </span>
                      </div>
                    ) : (
                      <span className="text-muted-foreground">-</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    <div className="flex justify-end gap-2">
                      {can("schedule", "update") && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleOpenDialog(schedule)}
                          aria-label="Edit schedule"
                        >
                          <Edit className="h-4 w-4" />
                        </Button>
                      )}
                      {can("schedule", "delete") && (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => handleDelete(schedule.id)}
                          className="text-destructive hover:text-destructive"
                          aria-label="Delete schedule"
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      <Dialog open={isDialogOpen} onOpenChange={setIsDialogOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{editingSchedule ? 'Edit Schedule' : 'Create Schedule'}</DialogTitle>
            <DialogDescription>
              Configure automated execution time and activation status.
            </DialogDescription>
          </DialogHeader>
          
          <div className="space-y-6 py-4">
            <div className="space-y-2">
              <Label>Schedule Name</Label>
              <Input 
                value={name} 
                onChange={(e) => setName(e.target.value)} 
                placeholder="e.g., Daily Backup"
              />
            </div>

            <div className="space-y-2">
              <Label>Frequency</Label>
              <VisualScheduleBuilder 
                value={cronExpression} 
                onChange={setCronExpression} 
              />
            </div>

            <div className="flex items-center space-x-2">
              <Switch 
                id="active-mode" 
                checked={isActive} 
                onCheckedChange={setIsActive} 
              />
              <Label htmlFor="active-mode">Enable this schedule immediately</Label>
            </div>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setIsDialogOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleSubmit} disabled={isSubmitting}>
              {isSubmitting ? 'Saving...' : 'Save Schedule'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function tryCronToString(cron: string) {
  try {
    const parts = cron.split(' ');
    if (parts.length !== 5) return cronstrue.toString(cron);
    
    const [min, hr, dom, mon, dow] = parts;
    
    // Convert UTC time to local time for display
    if (hr !== '*' && min !== '*') {
      const MINUTES_PER_DAY = 24 * 60;
      const offset = new Date().getTimezoneOffset();
      const totalMinutes = parseInt(hr) * 60 + parseInt(min) - offset;
      const normalized =
        ((totalMinutes % MINUTES_PER_DAY) + MINUTES_PER_DAY) % MINUTES_PER_DAY;
      const localHour = Math.floor(normalized / 60);
      const localMinute = normalized % 60;
      const timeStr = `${String(localHour).padStart(2, '0')}:${String(localMinute).padStart(2, '0')}`;
      
      if (dom === '*' && mon === '*' && dow === '*') {
        return `Daily at ${timeStr}`;
      } else if (dom === '*' && mon === '*' && dow !== '*') {
        return `Weekly at ${timeStr}`;
      } else if (dom !== '*' && mon === '*' && dow === '*') {
        return `Monthly on day ${dom} at ${timeStr}`;
      }
    }
    
    return cronstrue.toString(cron);
  } catch {
    return 'Invalid cron';
  }
}
