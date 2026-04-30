import React, { useState, useEffect } from "react";
import cronstrue from "cronstrue";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

interface VisualScheduleBuilderProps {
  value: string;
  onChange: (value: string) => void;
  className?: string;
}

type Frequency = "hourly" | "daily" | "weekly" | "monthly" | "custom";

const DAYS_OF_WEEK = [
  { value: "0", label: "Sunday" },
  { value: "1", label: "Monday" },
  { value: "2", label: "Tuesday" },
  { value: "3", label: "Wednesday" },
  { value: "4", label: "Thursday" },
  { value: "5", label: "Friday" },
  { value: "6", label: "Saturday" },
];

const MINUTES_PER_DAY = 24 * 60;

const normalizeMinutes = (totalMinutes: number) => {
  const normalized =
    ((totalMinutes % MINUTES_PER_DAY) + MINUTES_PER_DAY) % MINUTES_PER_DAY;
  return {
    hour: Math.floor(normalized / 60),
    minute: normalized % 60,
  };
};

const fromUTC = (utcHour: number, utcMinute: number) => {
  const offset = new Date().getTimezoneOffset();
  return normalizeMinutes(utcHour * 60 + utcMinute - offset);
};

const toUTC = (localHour: number, localMinute: number) => {
  const offset = new Date().getTimezoneOffset();
  return normalizeMinutes(localHour * 60 + localMinute + offset);
};

export function VisualScheduleBuilder({
  value,
  onChange,
  className,
}: VisualScheduleBuilderProps) {
  const [frequency, setFrequency] = useState<Frequency>("custom");
  const [minute, setMinute] = useState("0");
  const [hour, setHour] = useState("0");
  const [dayOfMonth, setDayOfMonth] = useState("1");
  const [selectedDays, setSelectedDays] = useState<string[]>([]);
  const [customCron, setCustomCron] = useState(value || "0 0 * * *");
  const [humanReadable, setHumanReadable] = useState("");

  // Convert UTC time to local time

  // Parse initial value to set state
  useEffect(() => {
    if (!value) return;

    // Simple heuristic to detect frequency
    const parts = value.split(" ");
    if (parts.length !== 5) {
      setFrequency("custom");
      setCustomCron(value);
      return;
    }

    const [min, hr, dom, mon, dow] = parts;

    if (
      min === "0" &&
      hr === "*" &&
      dom === "*" &&
      mon === "*" &&
      dow === "*"
    ) {
      setFrequency("hourly");
      setMinute("0");
    } else if (
      min !== "*" &&
      hr === "*" &&
      dom === "*" &&
      mon === "*" &&
      dow === "*"
    ) {
      setFrequency("hourly");
      setMinute(min);
    } else if (
      min !== "*" &&
      hr !== "*" &&
      dom === "*" &&
      mon === "*" &&
      dow === "*"
    ) {
      // Daily: convert UTC to local time
      setFrequency("daily");
      const local = fromUTC(parseInt(hr), parseInt(min));
      setMinute(String(local.minute));
      setHour(String(local.hour));
    } else if (
      min !== "*" &&
      hr !== "*" &&
      dom === "*" &&
      mon === "*" &&
      dow !== "*"
    ) {
      // Weekly: convert UTC to local time
      setFrequency("weekly");
      const local = fromUTC(parseInt(hr), parseInt(min));
      setMinute(String(local.minute));
      setHour(String(local.hour));
      setSelectedDays(dow.split(","));
    } else if (
      min !== "*" &&
      hr !== "*" &&
      dom !== "*" &&
      mon === "*" &&
      dow === "*"
    ) {
      // Monthly: convert UTC to local time
      setFrequency("monthly");
      const local = fromUTC(parseInt(hr), parseInt(min));
      setMinute(String(local.minute));
      setHour(String(local.hour));
      setDayOfMonth(dom);
    } else {
      setFrequency("custom");
      setCustomCron(value);
    }
  }, [value]); // Sync when value changes

  // Update human readable string - show local time for user
  useEffect(() => {
    try {
      if (frequency === "custom") {
        setHumanReadable(cronstrue.toString(value));
      } else {
        // For non-custom frequencies, show local time
        const parts = [];
        if (frequency === "hourly") {
          parts.push(`At minute ${minute}`);
        } else if (frequency === "daily") {
          parts.push(`At ${hour.padStart(2, "0")}:${minute.padStart(2, "0")}`);
        } else if (frequency === "weekly") {
          const dayNames = selectedDays
            .map((d) => DAYS_OF_WEEK.find((day) => day.value === d)?.label)
            .join(", ");
          parts.push(
            `At ${hour.padStart(2, "0")}:${minute.padStart(2, "0")} on ${dayNames}`
          );
        } else if (frequency === "monthly") {
          parts.push(
            `At ${hour.padStart(2, "0")}:${minute.padStart(2, "0")} on day ${dayOfMonth}`
          );
        }
        setHumanReadable(parts.join(" "));
      }
    } catch {
      setHumanReadable("Invalid cron expression");
    }
  }, [value, frequency, hour, minute, selectedDays, dayOfMonth]);

  // Convert local time to UTC

  // Update cron expression when state changes
  useEffect(() => {
    let newCron = "";
    switch (frequency) {
      case "hourly":
        newCron = `${minute} * * * *`;
        break;
      case "daily": {
        const utc = toUTC(parseInt(hour), parseInt(minute));
        newCron = `${utc.minute} ${utc.hour} * * *`;
        break;
      }
      case "weekly": {
        const utc = toUTC(parseInt(hour), parseInt(minute));
        const days = selectedDays.length > 0 ? selectedDays.join(",") : "*";
        newCron = `${utc.minute} ${utc.hour} * * ${days}`;
        break;
      }
      case "monthly": {
        const utc = toUTC(parseInt(hour), parseInt(minute));
        newCron = `${utc.minute} ${utc.hour} ${dayOfMonth} * *`;
        break;
      }
      case "custom":
        newCron = customCron;
        break;
    }

    if (newCron !== value) {
      onChange(newCron);
    }
  }, [frequency, minute, hour, dayOfMonth, selectedDays, customCron, onChange, value]);

  const handleFrequencyChange = (val: Frequency) => {
    setFrequency(val);
    // Set defaults when switching
    if (val === "hourly") setMinute("0");
    if (val === "daily") {
      setMinute("0");
      setHour("0");
    }
    if (val === "weekly") {
      setMinute("0");
      setHour("0");
      setSelectedDays(["1"]);
    }
    if (val === "monthly") {
      setMinute("0");
      setHour("0");
      setDayOfMonth("1");
    }
    if (val === "custom") setCustomCron(value || "0 0 * * *");
  };

  return (
    <div className={cn("space-y-4", className)}>
      <div className="flex flex-col space-y-2">
        <Label>Frequency</Label>
        <Select
          value={frequency}
          onValueChange={(v) => handleFrequencyChange(v as Frequency)}
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="hourly">Hourly</SelectItem>
            <SelectItem value="daily">Daily</SelectItem>
            <SelectItem value="weekly">Weekly</SelectItem>
            <SelectItem value="monthly">Monthly</SelectItem>
            <SelectItem value="custom">Custom (Advanced)</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <Card>
        <CardContent className="pt-6 space-y-4">
          {frequency === "hourly" && (
            <div className="flex items-center gap-2">
              <Label>At minute:</Label>
              <Input
                type="number"
                min="0"
                max="59"
                value={minute}
                onChange={(e) => setMinute(e.target.value)}
                className="w-20"
              />
            </div>
          )}

          {frequency === "daily" && (
            <div className="flex items-center gap-4">
              <div className="flex items-center gap-2">
                <Label>At hour:</Label>
                <Input
                  type="number"
                  min="0"
                  max="23"
                  value={hour}
                  onChange={(e) => setHour(e.target.value)}
                  className="w-20"
                />
              </div>
              <div className="flex items-center gap-2">
                <Label>At minute:</Label>
                <Input
                  type="number"
                  min="0"
                  max="59"
                  value={minute}
                  onChange={(e) => setMinute(e.target.value)}
                  className="w-20"
                />
              </div>
            </div>
          )}

          {frequency === "weekly" && (
            <div className="space-y-4">
              <div className="flex items-center gap-4">
                <div className="flex items-center gap-2">
                  <Label>At time:</Label>
                  <div className="flex items-center gap-1">
                    <Input
                      type="number"
                      min="0"
                      max="23"
                      value={hour}
                      onChange={(e) => setHour(e.target.value)}
                      className="w-16"
                    />
                    <span>:</span>
                    <Input
                      type="number"
                      min="0"
                      max="59"
                      value={minute}
                      onChange={(e) => setMinute(e.target.value)}
                      className="w-16"
                    />
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                <Label>On days:</Label>
                <div className="flex flex-wrap gap-4">
                  {DAYS_OF_WEEK.map((day) => (
                    <div
                      key={day.value}
                      className="flex items-center space-x-2"
                    >
                      <Checkbox
                        id={`day-${day.value}`}
                        checked={selectedDays.includes(day.value)}
                        onCheckedChange={(checked) => {
                          if (checked) {
                            setSelectedDays([...selectedDays, day.value]);
                          } else {
                            setSelectedDays(
                              selectedDays.filter((d) => d !== day.value)
                            );
                          }
                        }}
                      />
                      <label
                        htmlFor={`day-${day.value}`}
                        className="text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
                      >
                        {day.label}
                      </label>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {frequency === "monthly" && (
            <div className="flex items-center gap-4">
              <div className="flex items-center gap-2">
                <Label>On day:</Label>
                <Input
                  type="number"
                  min="1"
                  max="31"
                  value={dayOfMonth}
                  onChange={(e) => setDayOfMonth(e.target.value)}
                  className="w-20"
                />
              </div>
              <div className="flex items-center gap-2">
                <Label>At time:</Label>
                <div className="flex items-center gap-1">
                  <Input
                    type="number"
                    min="0"
                    max="23"
                    value={hour}
                    onChange={(e) => setHour(e.target.value)}
                    className="w-16"
                  />
                  <span>:</span>
                  <Input
                    type="number"
                    min="0"
                    max="59"
                    value={minute}
                    onChange={(e) => setMinute(e.target.value)}
                    className="w-16"
                  />
                </div>
              </div>
            </div>
          )}

          {frequency === "custom" && (
            <div className="space-y-2">
              <Label>Cron Expression</Label>
              <Input
                value={customCron}
                onChange={(e) => setCustomCron(e.target.value)}
                placeholder="0 0 * * *"
                className="font-mono"
              />
              <p className="text-xs text-muted-foreground">
                Format: minute hour day(month) month day(week)
              </p>
            </div>
          )}

          <div className="mt-4 p-3 bg-muted rounded-md text-sm">
            <span className="font-semibold">Preview: </span>
            <span className="text-muted-foreground">{humanReadable}</span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
