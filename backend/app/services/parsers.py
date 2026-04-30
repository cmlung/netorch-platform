"""
Parsers for data import and processing
"""

import json
from typing import Any


def parse_device_csv_row(row: dict[str, Any]) -> dict[str, Any]:
    """
    Parse and clean a single CSV row for device creation.

    Args:
        row: Dictionary representing a CSV row

    Returns:
        Cleaned dictionary ready for device creation

    Raises:
        ValueError: If parsing fails
    """
    # Parse tags
    tags = None
    if row.get("tags"):
        tags_str = row["tags"].strip()
        if tags_str:
            # Try to parse as JSON first
            try:
                parsed_tags = json.loads(tags_str)
                if isinstance(parsed_tags, dict):
                    tags = parsed_tags
                elif isinstance(parsed_tags, list):
                    # Convert list to dict
                    tags = {str(tag): "true" for tag in parsed_tags}
            except json.JSONDecodeError:
                # If not JSON, parse as comma-separated string
                tags = {}
                for item in tags_str.split(","):
                    item = item.strip()
                    if not item:
                        continue
                    if "=" in item:
                        k, v = item.split("=", 1)
                        tags[k.strip()] = v.strip()
                    else:
                        # Treat as key=true
                        tags[item] = "true"

    # Parse metadata
    metadata = None
    if row.get("metadata"):
        try:
            metadata = json.loads(row["metadata"])
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid metadata JSON: {e}")

    # Parse is_active
    is_active = True
    if row.get("is_active"):
        val = str(row["is_active"]).lower()
        is_active = val in ("true", "1", "yes", "on")

    return {
        "hostname": row.get("hostname"),
        "ip_address": row.get("ip_address"),
        "device_type": row.get("device_type"),
        "vendor": row.get("vendor"),
        "location": row.get("location") or None,
        "tags": tags,
        "metadata": metadata,
        "is_active": is_active,
    }
