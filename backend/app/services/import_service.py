"""
Import Service
Handles parsing of CSV and JSON data for bulk operations.
"""

import csv
import json
from io import StringIO
from typing import Any

from app.services.parsers import parse_device_csv_row


class ImportService:
    """Service for handling data imports"""

    @staticmethod
    def parse_csv_content(content: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Parse CSV content into a list of device data dictionaries.

        Args:
            content: CSV content string

        Returns:
            Tuple of (valid_data_list, errors_list)
        """
        valid_data = []
        errors = []

        try:
            csv_file = StringIO(content)
            reader = csv.DictReader(csv_file)

            if not reader.fieldnames:
                return [], [{"row": 0, "data": {}, "error": "Empty CSV or missing headers"}]

            for row_num, row in enumerate(reader, start=2):
                try:
                    # Parse row using existing parser
                    device_data = parse_device_csv_row(row)
                    valid_data.append(device_data)
                except Exception as e:
                    errors.append(
                        {
                            "row": row_num,
                            "data": dict(row),
                            "error": str(e),
                        }
                    )

        except Exception as e:
            errors.append(
                {
                    "row": 0,
                    "data": {},
                    "error": f"CSV parsing error: {str(e)}",
                }
            )

        return valid_data, errors

    @staticmethod
    def parse_json_content(content: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """
        Parse JSON content into a list of device data dictionaries.

        Args:
            content: JSON content string

        Returns:
            Tuple of (valid_data_list, errors_list)
        """
        valid_data = []
        errors = []

        try:
            data = json.loads(content)

            if not isinstance(data, list):
                return [], [
                    {
                        "index": 0,
                        "data": {},
                        "error": "JSON content must be an array of device objects",
                    }
                ]

            for index, item in enumerate(data):
                if not isinstance(item, dict):
                    errors.append(
                        {"index": index, "data": item, "error": "Item must be a dictionary"}
                    )
                    continue

                # Basic validation could go here, but for now we just pass it through
                # The actual validation happens during creation
                valid_data.append(item)

        except json.JSONDecodeError as e:
            errors.append(
                {
                    "index": 0,
                    "data": {},
                    "error": f"JSON parsing error: {str(e)}",
                }
            )
        except Exception as e:
            errors.append(
                {
                    "index": 0,
                    "data": {},
                    "error": str(e),
                }
            )

        return valid_data, errors
