"""
NetworkConfigChunker Service

將網路設備配置切分為語意區塊，用於 RAG 向量檢索。
基於 section-based chunking 策略，識別 interface、routing protocol、ACL 等區段。
"""

import hashlib
import re
from dataclasses import dataclass
from typing import ClassVar

from app.core.config import settings


@dataclass
class ConfigChunkData:
    """配置切分結果的資料類別"""

    section_type: str
    section_name: str | None
    chunk_index: int
    content: str
    content_hash: str


class NetworkConfigChunker:
    """
    網路設備配置切分器

    將設備配置依語意區段切分，保留完整的 sub-configuration。
    支援 Cisco IOS/IOS-XE/NX-OS、Arista EOS 等常見網路設備配置格式。
    """

    # Section patterns for network device configs
    # Order matters: more specific patterns should come first
    SECTION_PATTERNS: ClassVar[dict[str, str]] = {
        "interface": r"^interface\s+\S+",
        "router_bgp": r"^router\s+bgp\s+\d+",
        "router_ospf": r"^router\s+ospf\s+\d+",
        "router_eigrp": r"^router\s+eigrp\s+\S+",
        "router_rip": r"^router\s+rip",
        "router_isis": r"^router\s+isis\s*\S*",
        "ip_route": r"^ip\s+route\s+",
        "ipv6_route": r"^ipv6\s+route\s+",
        "acl_extended": r"^ip\s+access-list\s+extended\s+\S+",
        "acl_standard": r"^ip\s+access-list\s+standard\s+\S+",
        "acl_named": r"^(ip\s+)?access-list\s+\S+",
        "prefix_list": r"^ip\s+prefix-list\s+\S+",
        "route_map": r"^route-map\s+\S+",
        "vlan_range": r"^vlan\s+\d+-\d+",
        "vlan": r"^vlan\s+\d+",
        "spanning_tree": r"^spanning-tree\s+",
        "vtp": r"^vtp\s+",
        "ntp": r"^ntp\s+",
        "snmp": r"^snmp-server\s+",
        "logging": r"^logging\s+",
        "aaa": r"^aaa\s+",
        "tacacs": r"^tacacs\s+",
        "radius": r"^radius\s+",
        "username": r"^username\s+",
        "enable": r"^enable\s+",
        "line_con": r"^line\s+con\s+\d+",
        "line_vty": r"^line\s+vty\s+\d+",
        "line_aux": r"^line\s+aux\s+\d+",
        "class_map": r"^class-map\s+",
        "policy_map": r"^policy-map\s+",
        "service_policy": r"^service-policy\s+",
        "crypto": r"^crypto\s+",
        "ip_sla": r"^ip\s+sla\s+\d+",
        "track": r"^track\s+\d+",
        "vrf": r"^(ip\s+)?vrf\s+\S+",
        "mpls": r"^mpls\s+",
        "banner": r"^banner\s+\S+",
        "alias": r"^alias\s+",
        "archive": r"^archive\s*$",
        "control_plane": r"^control-plane\s*$",
    }

    # Patterns that indicate end of a section
    END_SECTION_MARKERS = ["!", "exit", "end"]

    def __init__(
        self,
        target_tokens: int | None = None,
        max_tokens: int | None = None,
        overlap_tokens: int | None = None,
    ):
        """
        初始化切分器

        Args:
            target_tokens: 目標 chunk 大小 (tokens)
            max_tokens: 最大 chunk 大小 (tokens)
            overlap_tokens: chunk 重疊 tokens
        """
        self.target_tokens = target_tokens or settings.chunk_target_tokens
        self.max_tokens = max_tokens or settings.chunk_max_tokens
        self.overlap_tokens = overlap_tokens or settings.chunk_overlap_tokens

    def chunk_config(
        self,
        config_content: str,
        device_hostname: str | None = None,
        device_type: str | None = None,
        device_ip: str | None = None,
    ) -> list[ConfigChunkData]:
        """
        將設備配置切分為語意區塊

        Args:
            config_content: 完整配置內容
            device_hostname: 設備主機名 (用於加入 context header)
            device_type: 設備類型
            device_ip: 設備 IP

        Returns:
            切分後的 ConfigChunkData 列表
        """
        if not config_content or not config_content.strip():
            return []

        # Build device context header
        context_header = self._build_context_header(device_hostname, device_type, device_ip)

        # Parse config into sections
        sections = self._parse_sections(config_content)

        # Convert sections to chunks
        chunks = []
        for idx, section in enumerate(sections):
            # Add context header to each chunk
            if context_header:
                chunk_content = f"{context_header}\n{section['content']}"
            else:
                chunk_content = section['content']

            # Check token size and split if necessary
            chunk_tokens = self._estimate_tokens(chunk_content)

            if chunk_tokens > self.max_tokens:
                # Split large sections
                sub_chunks = self._split_large_section(
                    section['content'],
                    section['type'],
                    section['name'],
                    context_header,
                )
                for sub_idx, sub_chunk in enumerate(sub_chunks):
                    chunks.append(ConfigChunkData(
                        section_type=section['type'],
                        section_name=section['name'],
                        chunk_index=len(chunks),
                        content=sub_chunk,
                        content_hash=self._hash_content(sub_chunk),
                    ))
            else:
                chunks.append(ConfigChunkData(
                    section_type=section['type'],
                    section_name=section['name'],
                    chunk_index=idx,
                    content=chunk_content,
                    content_hash=self._hash_content(chunk_content),
                ))

        # Merge small chunks
        merged_chunks = self._merge_small_chunks(chunks)

        # Re-index after merging
        for idx, chunk in enumerate(merged_chunks):
            chunk.chunk_index = idx

        return merged_chunks

    def _build_context_header(
        self,
        hostname: str | None,
        device_type: str | None,
        ip: str | None,
    ) -> str:
        """建立 device context header"""
        if not hostname and not device_type and not ip:
            return ""

        lines = ["! Device Context:"]
        if hostname:
            lines.append(f"! Hostname: {hostname}")
        if ip:
            lines.append(f"! IP: {ip}")
        if device_type:
            lines.append(f"! Type: {device_type}")
        lines.append("!")

        return "\n".join(lines)

    def _parse_sections(self, config_content: str) -> list[dict]:
        """
        解析配置為語意區段

        Returns:
            List of dicts with 'type', 'name', 'content', 'start_line', 'end_line'
        """
        lines = config_content.split('\n')
        sections = []
        current_section = None
        current_lines = []
        general_lines = []

        for line_num, line in enumerate(lines):
            stripped = line.strip()

            # Check if this line starts a new section
            section_match = self._match_section_start(stripped)

            if section_match:
                # Save previous section if exists
                if current_section:
                    sections.append({
                        'type': current_section['type'],
                        'name': current_section['name'],
                        'content': '\n'.join(current_lines),
                    })
                elif current_lines:
                    general_lines.extend(current_lines)

                # Start new section
                current_section = section_match
                current_lines = [line]

            elif current_section:
                # Check for section end
                if stripped in self.END_SECTION_MARKERS or stripped == '':
                    current_lines.append(line)
                    # Only end section if it's a '!' marker (block separator)
                    if stripped == '!':
                        sections.append({
                            'type': current_section['type'],
                            'name': current_section['name'],
                            'content': '\n'.join(current_lines),
                        })
                        current_section = None
                        current_lines = []
                else:
                    # Continue current section
                    current_lines.append(line)
            else:
                # No current section, collect as general
                if stripped and stripped != '!':
                    general_lines.append(line)

        # Don't forget the last section
        if current_section and current_lines:
            sections.append({
                'type': current_section['type'],
                'name': current_section['name'],
                'content': '\n'.join(current_lines),
            })
        elif current_lines:
            general_lines.extend(current_lines)

        # Add general section if there are unclassified lines
        if general_lines:
            # Split general lines into chunks
            general_content = '\n'.join(general_lines)
            if general_content.strip():
                sections.insert(0, {
                    'type': 'general',
                    'name': None,
                    'content': general_content,
                })

        return sections

    def _match_section_start(self, line: str) -> dict | None:
        """
        檢查行是否為區段起始

        Returns:
            Dict with 'type' and 'name' if match, None otherwise
        """
        for section_type, pattern in self.SECTION_PATTERNS.items():
            if re.match(pattern, line, re.IGNORECASE):
                # Extract section name from the line
                name = self._extract_section_name(line, section_type)
                return {'type': section_type, 'name': name}
        return None

    def _extract_section_name(self, line: str, section_type: str) -> str | None:
        """從行中提取區段名稱"""
        # Interface: "interface GigabitEthernet0/1" -> "GigabitEthernet0/1"
        if section_type == 'interface':
            match = re.match(r'^interface\s+(\S+)', line, re.IGNORECASE)
            return match.group(1) if match else None

        # Router protocols: "router ospf 1" -> "ospf 1"
        if section_type.startswith('router_'):
            match = re.match(r'^router\s+(\S+(?:\s+\S+)?)', line, re.IGNORECASE)
            return match.group(1) if match else None

        # ACL: "ip access-list extended MY_ACL" -> "MY_ACL"
        if section_type.startswith('acl'):
            match = re.match(
                r'^(?:ip\s+)?access-list\s+(?:extended|standard)?\s*(\S+)',
                line,
                re.IGNORECASE,
            )
            return match.group(1) if match else None

        # VLAN: "vlan 100" -> "100"
        if section_type == 'vlan':
            match = re.match(r'^vlan\s+(\d+)', line, re.IGNORECASE)
            return match.group(1) if match else None

        # Route-map: "route-map MY_MAP permit 10" -> "MY_MAP"
        if section_type == 'route_map':
            match = re.match(r'^route-map\s+(\S+)', line, re.IGNORECASE)
            return match.group(1) if match else None

        # Line: "line vty 0 4" -> "vty 0 4"
        if section_type.startswith('line_'):
            match = re.match(r'^line\s+(.+)$', line, re.IGNORECASE)
            return match.group(1) if match else None

        # VRF: "vrf definition MGMT" -> "MGMT"
        if section_type == 'vrf':
            match = re.match(r'^(?:ip\s+)?vrf\s+(?:definition\s+)?(\S+)', line, re.IGNORECASE)
            return match.group(1) if match else None

        return None

    def _split_large_section(
        self,
        content: str,
        section_type: str,
        section_name: str | None,
        context_header: str,
    ) -> list[str]:
        """將過大的區段切分為多個 chunks"""
        lines = content.split('\n')
        chunks = []
        current_chunk_lines = []
        current_tokens = self._estimate_tokens(context_header) if context_header else 0

        for line in lines:
            line_tokens = self._estimate_tokens(line)

            if current_tokens + line_tokens > self.target_tokens and current_chunk_lines:
                # Save current chunk
                chunk_content = '\n'.join(current_chunk_lines)
                if context_header:
                    chunk_content = f"{context_header}\n{chunk_content}"
                chunks.append(chunk_content)

                # Start new chunk with overlap
                overlap_start = max(0, len(current_chunk_lines) - 5)  # Keep last 5 lines as overlap
                current_chunk_lines = current_chunk_lines[overlap_start:]
                current_tokens = self._estimate_tokens('\n'.join(current_chunk_lines))
                if context_header:
                    current_tokens += self._estimate_tokens(context_header)

            current_chunk_lines.append(line)
            current_tokens += line_tokens

        # Don't forget the last chunk
        if current_chunk_lines:
            chunk_content = '\n'.join(current_chunk_lines)
            if context_header:
                chunk_content = f"{context_header}\n{chunk_content}"
            chunks.append(chunk_content)

        return chunks

    def _merge_small_chunks(self, chunks: list[ConfigChunkData]) -> list[ConfigChunkData]:
        """
        合併過小的 chunks

        改進策略:
        1. 只合併相同 section_type 的 chunks
        2. 保留第一個 chunk 的 section_type（不再變成 "merged"）
        3. section_name 合併為 "name1, name2" 格式
        """
        if not chunks:
            return []

        merged = []
        current_merged = None

        # 降低合併門檻：只有非常小的 chunks 才合併 (< target_tokens // 4)
        merge_threshold = self.target_tokens // 4

        for chunk in chunks:
            chunk_tokens = self._estimate_tokens(chunk.content)

            if chunk_tokens >= merge_threshold:
                # Chunk is large enough, keep as is
                if current_merged:
                    merged.append(current_merged)
                    current_merged = None
                merged.append(chunk)
            else:
                # Small chunk, try to merge with same section_type only
                if current_merged:
                    # 只有相同 section_type 才合併
                    same_type = current_merged.section_type == chunk.section_type
                    merged_tokens = self._estimate_tokens(current_merged.content)
                    can_fit = merged_tokens + chunk_tokens <= self.target_tokens

                    if same_type and can_fit:
                        # Merge with current (保留 section_type)
                        # 合併 section_name，但限制長度避免超過 DB 欄位限制 (255)
                        merged_names = None
                        if current_merged.section_name and chunk.section_name:
                            merged_names = f"{current_merged.section_name}, {chunk.section_name}"
                            if len(merged_names) > 250:
                                merged_names = merged_names[:247] + "..."
                        elif current_merged.section_name:
                            merged_names = current_merged.section_name
                        elif chunk.section_name:
                            merged_names = chunk.section_name

                        current_merged = ConfigChunkData(
                            section_type=current_merged.section_type,  # 保留原本的 type
                            section_name=merged_names,
                            chunk_index=current_merged.chunk_index,
                            content=f"{current_merged.content}\n\n{chunk.content}",
                            content_hash=self._hash_content(f"{current_merged.content}\n\n{chunk.content}"),
                        )
                    else:
                        # Can't merge (不同類型或太大), save current and start new
                        merged.append(current_merged)
                        current_merged = chunk
                else:
                    current_merged = chunk

        # Don't forget the last merged chunk
        if current_merged:
            merged.append(current_merged)

        return merged

    def _estimate_tokens(self, text: str) -> int:
        """估算 token 數量 (約 4 字元 = 1 token)"""
        return len(text) // 4

    def _hash_content(self, content: str) -> str:
        """計算內容 SHA256 hash"""
        return hashlib.sha256(content.encode('utf-8')).hexdigest()
