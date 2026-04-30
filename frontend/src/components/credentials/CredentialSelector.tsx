import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { credentialsApi } from "@/lib/api/credentials";
import { Check, ChevronsUpDown, Loader2, Key, Lock } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Label } from "@/components/ui/label";

interface CredentialSelectorProps {
  value?: string;
  onSelect: (value: string) => void;
  label?: string;
  placeholder?: string;
  className?: string;
}

export function CredentialSelector({
  value,
  onSelect,
  label = "Select Credential",
  placeholder = "Search credentials...",
  className,
}: CredentialSelectorProps) {
  const [open, setOpen] = useState(false);
  const { data: response, isLoading } = useQuery({
    queryKey: ["credentials"],
    queryFn: () => credentialsApi.list({ page: 1, page_size: 100 }),
  });

  const credentials = response?.data || [];
  const selectedCredential = credentials.find((c) => c.id === value);

  const getIcon = (type: string) => {
    switch (type) {
      case "ssh_key":
      case "api_token":
        return <Key className="mr-2 h-4 w-4 text-muted-foreground" />;
      case "password":
        return <Lock className="mr-2 h-4 w-4 text-muted-foreground" />;
      default:
        return <Key className="mr-2 h-4 w-4 text-muted-foreground" />;
    }
  };

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      {label && <Label>{label}</Label>}
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            variant="outline"
            role="combobox"
            aria-expanded={open}
            className="w-full justify-between font-normal"
            disabled={isLoading}
          >
            {isLoading ? (
              <span className="flex items-center">
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Loading...
              </span>
            ) : selectedCredential ? (
              <span className="flex items-center truncate">
                {getIcon(selectedCredential.credential_type)}
                {selectedCredential.name}
                <span className="ml-2 text-xs text-muted-foreground">
                  ({selectedCredential.credential_type})
                </span>
              </span>
            ) : (
              <span className="text-muted-foreground">{placeholder}</span>
            )}
            <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-[400px] p-0" align="start">
          <Command>
            <CommandInput placeholder="Search credentials..." />
            <CommandList>
              <CommandEmpty>No credential found.</CommandEmpty>
              <CommandGroup>
                {credentials.map((cred) => (
                  <CommandItem
                    key={cred.id}
                    value={cred.name}
                    onSelect={() => {
                      onSelect(cred.id === value ? "" : cred.id);
                      setOpen(false);
                    }}
                  >
                    <Check
                      className={cn(
                        "mr-2 h-4 w-4",
                        value === cred.id ? "opacity-100" : "opacity-0"
                      )}
                    />
                    {getIcon(cred.credential_type)}
                    <div className="flex flex-col">
                      <span>{cred.name}</span>
                      <span className="text-xs text-muted-foreground">
                        {cred.username ? `${cred.username} • ` : ""}
                        {cred.metadata?.service_name ? `${cred.metadata.service_name} • ` : ""}
                        {cred.credential_type}
                      </span>
                    </div>
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
    </div>
  );
}
