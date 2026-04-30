"use client";

import React, { useState } from "react";
import { CodeEditorWithToolbar } from "@/components/editor";

const pythonExample = `# Network Automation Script Example
import netmiko
from netmiko import ConnectHandler

def configure_device(device_info):
    """Connect to device and configure settings"""
    try:
        connection = ConnectHandler(**device_info)
        output = connection.send_command("show version")
        print(output)
        connection.disconnect()
        return True
    except Exception as e:
        print(f"Error: {e}")
        return False

if __name__ == "__main__":
    device = {
        "device_type": "cisco_ios",
        "host": "192.168.1.1",
        "username": "admin",
        "password": "password"
    }
    configure_device(device)
`;

const yamlExample = `---
- name: Configure Network Devices
  hosts: all
  gather_facts: no
  tasks:
    - name: Get device version
      ios_command:
        commands:
          - show version
      register: version_output

    - name: Display version
      debug:
        var: version_output.stdout_lines

    - name: Configure interface
      ios_config:
        lines:
          - description Configured by Ansible
          - ip address 192.168.1.1 255.255.255.0
        parents: interface GigabitEthernet0/1
`;

export default function EditorDemoPage() {
  const [pythonCode, setPythonCode] = useState(pythonExample);
  const [yamlCode, setYamlCode] = useState(yamlExample);
  const [activeTab, setActiveTab] = useState<"python" | "yaml">("python");

  return (
    <div className="container mx-auto p-6 space-y-6">
      <div>
        <h1 className="text-3xl font-bold">Code Editor Demo</h1>
        <p className="text-muted-foreground mt-2">
          Monaco Editor 整合示範 - 支援 Python 和 YAML syntax
          highlighting、autocomplete 和 error markers
        </p>
      </div>

      {/* Tab selector */}
      <div className="flex gap-2 border-b">
        <button
          onClick={() => setActiveTab("python")}
          className={`px-4 py-2 font-medium transition-colors ${
            activeTab === "python"
              ? "border-b-2 border-primary text-primary"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          Python Script
        </button>
        <button
          onClick={() => setActiveTab("yaml")}
          className={`px-4 py-2 font-medium transition-colors ${
            activeTab === "yaml"
              ? "border-b-2 border-primary text-primary"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          Ansible Playbook (YAML)
        </button>
      </div>

      {/* Editor */}
      <div className="border rounded-lg overflow-hidden">
        {activeTab === "python" ? (
          <CodeEditorWithToolbar
            value={pythonCode}
            onChange={(value) => setPythonCode(value || "")}
            initialLanguage="python"
            height="600px"
            showToolbar={true}
            showErrors={true}
            allowThemeChange={true}
            allowFormat={true}
            allowReset={true}
            allowFullscreen={true}
            originalValue={pythonExample}
            minimap={true}
            enableAutocomplete={true}
            enableValidation={true}
          />
        ) : (
          <CodeEditorWithToolbar
            value={yamlCode}
            onChange={(value) => setYamlCode(value || "")}
            initialLanguage="yaml"
            height="600px"
            showToolbar={true}
            showErrors={true}
            allowThemeChange={true}
            allowFormat={true}
            allowReset={true}
            allowFullscreen={true}
            originalValue={yamlExample}
            minimap={true}
            enableAutocomplete={true}
            enableValidation={true}
          />
        )}
      </div>

      {/* Features list */}
      <div className="grid md:grid-cols-2 gap-4">
        <div className="border rounded-lg p-4">
          <h3 className="font-semibold mb-2">✨ Editor Features</h3>
          <ul className="space-y-1 text-sm text-muted-foreground">
            <li>• Syntax highlighting for Python and YAML</li>
            <li>• IntelliSense and autocomplete</li>
            <li>• Error markers and validation</li>
            <li>• Code formatting (Shift+Alt+F)</li>
            <li>• Bracket pair colorization</li>
            <li>• Minimap navigation</li>
            <li>• Fullscreen mode</li>
          </ul>
        </div>

        <div className="border rounded-lg p-4">
          <h3 className="font-semibold mb-2">🎨 Customization</h3>
          <ul className="space-y-1 text-sm text-muted-foreground">
            <li>• Multiple themes (Light, Dark, High Contrast)</li>
            <li>• Adjustable font size</li>
            <li>• Configurable line numbers</li>
            <li>• Word wrap options</li>
            <li>• Custom validation rules</li>
            <li>• Keyboard shortcuts</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
