import { useState, useEffect } from "react";
import { Copy, Check, BookOpen, Variable } from "lucide-react";
import { toast } from "sonner";

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui/tabs";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

interface ScriptVariableReferenceProps {
  scriptType: "python" | "ansible" | "ios_command";
}

interface VariableItem {
  name: string;
  description: string;
  example?: string;
}

interface VariableGroup {
  title: string;
  variables: VariableItem[];
}

const PYTHON_VARIABLES: VariableGroup[] = [
  {
    title: "Device Variables",
    variables: [
      { name: "DEVICE_IP", description: "Target device IP address" },
      { name: "DEVICE_HOSTNAME", description: "Target device hostname" },
      { name: "DEVICE_TYPE", description: "Device platform type (e.g., cisco_ios)" },
      { name: "DEVICE_VENDOR", description: "Device vendor (if available)" },
      { name: "DEVICE_LOCATION", description: "Device location (if available)" },
    ],
  },
  {
    title: "Credential Variables",
    variables: [
      { name: "CREDENTIAL_USERNAME", description: "Username for authentication" },
      { name: "CREDENTIAL_PASSWORD", description: "Decrypted password" },
      { name: "CREDENTIAL_API_TOKEN", description: "Decrypted API token (if applicable)" },
    ],
  },
  {
    title: "Task Parameters",
    variables: [
      { 
        name: "TASK_PARAM_<NAME>", 
        description: "Custom task parameters (uppercase, prefixed)",
        example: "TASK_PARAM_VLAN_ID" 
      },
    ],
  },
  {
    title: "Group Variables",
    variables: [
      { 
        name: "<VAR_NAME>", 
        description: "Variables defined in Device Groups (injected as-is)",
        example: "MIST_ORG_ID" 
      },
    ],
  },
];

const ANSIBLE_VARIABLES: VariableGroup[] = [
  {
    title: "Inventory Variables",
    variables: [
      { name: "ansible_host", description: "Target device IP or hostname" },
      { name: "ansible_user", description: "SSH username" },
      { name: "ansible_password", description: "SSH password" },
      { name: "ansible_network_os", description: "Network OS (e.g., ios, eos)" },
      { name: "ansible_connection", description: "Connection type (usually network_cli)" },
    ],
  },
  {
    title: "Group Variables",
    variables: [
      { 
        name: "<var_name>", 
        description: "Variables defined in Device Groups (injected as host vars)",
        example: "dns_server" 
      },
    ],
  },
];

const IOS_COMMAND_VARIABLES: VariableGroup[] = [
  {
    title: "Template Variables",
    variables: [
      { name: "{{hostname}}", description: "Target device hostname" },
      { name: "{{ip}}", description: "Target device IP address" },
      { name: "{{interface}}", description: "Target interface name" },
      { name: "{{vlan_id}}", description: "VLAN ID value" },
    ],
  },
  {
    title: "Credential Variables",
    variables: [
      { name: "{{username}}", description: "Credential username" },
      { name: "{{password}}", description: "Credential password" },
    ],
  },
];

export function ScriptVariableReference({ scriptType }: ScriptVariableReferenceProps) {
  const [activeTab, setActiveTab] = useState<string>(scriptType);

  // Sync tab with prop change
  useEffect(() => {
    setActiveTab(scriptType);
  }, [scriptType]);

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    toast.success("Copied to clipboard", {
      description: text,
      icon: <Check className="h-4 w-4 text-green-500" />,
      duration: 1500,
    });
  };

  const renderVariableGroup = (group: VariableGroup) => (
    <Card key={group.title} className="mb-4">
      <CardHeader className="py-3 px-4 bg-muted/30">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <Variable className="h-4 w-4 text-muted-foreground" />
          {group.title}
        </CardTitle>
      </CardHeader>
      <CardContent className="p-0">
        <div className="divide-y">
          {group.variables.map((variable) => (
            <div 
              key={variable.name} 
              className="p-3 hover:bg-muted/50 transition-colors group cursor-pointer"
              onClick={() => copyToClipboard(variable.name)}
            >
              <div className="flex items-center justify-between mb-1">
                <code className="text-xs font-mono bg-muted px-1.5 py-0.5 rounded border text-primary font-semibold group-hover:border-primary/50 transition-colors">
                  {variable.name}
                </code>
                <Copy className="h-3 w-3 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
              </div>
              <p className="text-xs text-muted-foreground">
                {variable.description}
              </p>
              {variable.example && (
                <p className="text-[10px] text-muted-foreground/70 mt-1 italic">
                  Example: {variable.example}
                </p>
              )}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );

  return (
    <Sheet>
      <SheetTrigger asChild>
        <Button variant="ghost" size="sm" className="h-8 gap-2 text-muted-foreground hover:text-foreground">
          <BookOpen className="h-4 w-4" />
          <span className="text-xs">Variables</span>
        </Button>
      </SheetTrigger>
      <SheetContent className="w-[400px] sm:w-[540px] flex flex-col p-0">
        <SheetHeader className="p-6 pb-2">
          <SheetTitle>Variable Reference</SheetTitle>
          <SheetDescription>
            Available variables for your automation scripts. Click to copy.
          </SheetDescription>
        </SheetHeader>
        
        <Tabs value={activeTab} onValueChange={setActiveTab} className="flex-1 flex flex-col overflow-hidden">
          <div className="px-6 pb-2">
            <TabsList className="w-full grid grid-cols-3">
              <TabsTrigger value="python">Python</TabsTrigger>
              <TabsTrigger value="ansible">Ansible</TabsTrigger>
              <TabsTrigger value="ios_command">IOS Command</TabsTrigger>
            </TabsList>
          </div>
          
          <ScrollArea className="flex-1 px-6">
            <TabsContent value="python" className="mt-2 pb-6 space-y-4">
              <div className="text-xs text-muted-foreground mb-4 bg-blue-500/10 text-blue-500 p-3 rounded-md border border-blue-500/20">
                Python scripts receive these variables as <strong>Environment Variables</strong>.
                <br />
                Access them using <code className="bg-background/50 px-1 rounded">os.environ.get(&apos;VAR_NAME&apos;)</code>.
              </div>
              {PYTHON_VARIABLES.map(renderVariableGroup)}
            </TabsContent>
            
            <TabsContent value="ansible" className="mt-2 pb-6 space-y-4">
              <div className="text-xs text-muted-foreground mb-4 bg-orange-500/10 text-orange-500 p-3 rounded-md border border-orange-500/20">
                Ansible playbooks receive these as <strong>Inventory Variables</strong>.
                <br />
                Access them using Jinja2 syntax <code className="bg-background/50 px-1 rounded">{"{{ var_name }}"}</code>.
              </div>
              {ANSIBLE_VARIABLES.map(renderVariableGroup)}
            </TabsContent>

            <TabsContent value="ios_command" className="mt-2 pb-6 space-y-4">
              <div className="text-xs text-muted-foreground mb-4 bg-amber-500/10 text-amber-500 p-3 rounded-md border border-amber-500/20">
                IOS command scripts use template variables in command text.
                <br />
                Use syntax <code className="bg-background/50 px-1 rounded">{"{{ variable_name }}"}</code>.
              </div>
              {IOS_COMMAND_VARIABLES.map(renderVariableGroup)}
            </TabsContent>
          </ScrollArea>
        </Tabs>
      </SheetContent>
    </Sheet>
  );
}
