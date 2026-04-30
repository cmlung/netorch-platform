"use client";

import * as React from "react";
import { format } from "date-fns";
import { Calendar as CalendarIcon } from "lucide-react";
import { DateRange } from "react-day-picker";

import { cn } from "@/lib/utils";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";

interface DatePickerWithRangeProps extends React.HTMLAttributes<HTMLDivElement> {
  date: DateRange | undefined;
  onDateChange: (date: DateRange | undefined) => void;
}

export function DatePickerWithRange({
  className,
  date,
  onDateChange,
}: DatePickerWithRangeProps) {
  const handleTimeChange = (type: "from" | "to", value: string) => {
    if (!date) return;
    
    const [hours, minutes, seconds] = value.split(":").map(Number);
    const newDate = type === "from" ? (date.from ? new Date(date.from) : null) : (date.to ? new Date(date.to) : null);
    
    if (newDate) {
      newDate.setHours(hours || 0);
      newDate.setMinutes(minutes || 0);
      newDate.setSeconds(seconds || 0);
      
      onDateChange({
        ...date,
        [type]: newDate,
      });
    }
  };

  return (
    <div className={cn("grid gap-2", className)}>
      <Popover>
        <PopoverTrigger asChild>
          <Button
            id="date"
            variant={"outline"}
            className={cn(
              "w-auto justify-start text-left font-normal",
              !date && "text-muted-foreground"
            )}
          >
            <CalendarIcon className="mr-2 h-4 w-4" />
            {date?.from ? (
              date.to ? (
                <>
                  {format(date.from, "yyyy-MM-dd HH:mm:ss")} -{" "}
                  {format(date.to, "yyyy-MM-dd HH:mm:ss")}
                </>
              ) : (
                format(date.from, "yyyy-MM-dd HH:mm:ss")
              )
            ) : (
              <span>Pick a date range</span>
            )}
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-auto p-0" align="start">
          <Calendar
            initialFocus
            mode="range"
            defaultMonth={date?.from}
            selected={date}
            onSelect={onDateChange}
            numberOfMonths={2}
          />
          <div className="p-3 border-t border-border grid grid-cols-2 gap-4">
            <div className="flex flex-col gap-2">
              <Label className="text-xs">Start Time</Label>
              <Input
                type="time"
                step="1"
                className="h-8"
                value={date?.from ? format(date.from, "HH:mm:ss") : ""}
                onChange={(e) => handleTimeChange("from", e.target.value)}
                disabled={!date?.from}
              />
            </div>
            <div className="flex flex-col gap-2">
              <Label className="text-xs">End Time</Label>
              <Input
                type="time"
                step="1"
                className="h-8"
                value={date?.to ? format(date.to, "HH:mm:ss") : ""}
                onChange={(e) => handleTimeChange("to", e.target.value)}
                disabled={!date?.to}
              />
            </div>
          </div>
        </PopoverContent>
      </Popover>
    </div>
  );
}
