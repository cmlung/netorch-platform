"use client";

import React, { useRef, useState } from "react";
import { CodeEditor, CodeEditorRef } from "@/components/editor/CodeEditor";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// Test cases with various YAML syntax issues
const testCases = [
  {
    name: "語法正確的 YAML",
    yaml: `---
- name: Configure network devices
  hosts: routers
  gather_facts: yes
  tasks:
    - name: Show version
      ios_command:
        commands:
          - show version
      register: version_output
    - name: Display output
      debug:
        var: version_output`,
  },
  {
    name: "缺少空格的 YAML",
    yaml: `---
- name:Configure network devices
  hosts:routers
  gather_facts:yes
  tasks:
    - name:Show version
      ios_command:
        commands:
          - show version
      register:version_output`,
  },
  {
    name: "縮排不一致的 YAML",
    yaml: `---
- name: Configure network devices
hosts: routers
gather_facts: yes
tasks:
- name: Show version
  command: show version
- name: Display output
  debug:
  msg: Done`,
  },
  {
    name: "混合問題的 YAML",
    yaml: `---
- name:Test playbook
hosts:all
  tasks:
  - name:First task
  debug:
    msg:Hello
    - name: Second task
  command:echo test`,
  },
  {
    name: "複雜的 Ansible Playbook",
    yaml: `---
- name:Network Configuration
hosts:switches
  become:yes
  vars:
    vlan_id:100
  tasks:
    - name:Configure VLAN
    ios_config:
      lines:
        - vlan {{ vlan_id }}
        - name Production
    - name:Verify configuration
      ios_command:
        commands:
          - show vlan brief
      register:vlan_output
    - name:Display result
      debug:
        var:vlan_output`,
  },
];

export default function TestYamlFormatterPage() {
  const [selectedTest, setSelectedTest] = useState(0);
  const [yamlContent, setYamlContent] = useState(testCases[0].yaml);
  const editorRef = useRef<CodeEditorRef>(null);

  const handleFormat = async () => {
    if (editorRef.current) {
      await editorRef.current.formatDocument();
    }
  };

  const handleReset = () => {
    setYamlContent(testCases[selectedTest].yaml);
  };

  const handleTestChange = (index: number) => {
    setSelectedTest(index);
    setYamlContent(testCases[index].yaml);
  };

  return (
    <div className="container mx-auto p-6 space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>YAML Formatter 測試頁面</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex gap-2 flex-wrap">
            {testCases.map((test, index) => (
              <Button
                key={index}
                variant={selectedTest === index ? "default" : "outline"}
                onClick={() => handleTestChange(index)}
              >
                {test.name}
              </Button>
            ))}
          </div>

          <div className="flex gap-2">
            <Button onClick={handleFormat} variant="default">
              Format
            </Button>
            <Button onClick={handleReset} variant="outline">
              Reset
            </Button>
          </div>

          <div className="border rounded-lg overflow-hidden">
            <CodeEditor
              ref={editorRef}
              value={yamlContent}
              onChange={(value) => setYamlContent(value || "")}
              language="yaml"
              height="600px"
              theme="netorch-dark"
            />
          </div>

          <div className="text-sm text-muted-foreground">
            <p className="font-semibold mb-2">測試說明：</p>
            <ul className="list-disc list-inside space-y-1">
              <li>選擇不同的測試案例</li>
              <li>點擊 Format 按鈕格式化 YAML</li>
              <li>點擊 Reset 按鈕恢復原始內容</li>
              <li>Formatter 會先嘗試使用 js-yaml（語法正確的 YAML）</li>
              <li>如果失敗，會使用寬容的逐行格式化（可處理語法錯誤）</li>
            </ul>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
