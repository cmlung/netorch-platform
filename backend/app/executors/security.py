"""
Security Validator for Script Execution

Provides AST-based validation to prevent dangerous operations in user scripts.
"""

import ast
from typing import Any, Literal


class SecurityValidator:
    """
    Validates Python scripts for security violations using AST analysis.

    Prevents usage of dangerous modules and built-in functions that could
    lead to Remote Code Execution (RCE) or system compromise.
    """

    # Modules that are strictly forbidden
    DANGEROUS_IMPORTS: set[str] = {
        "sys",
        "subprocess",
        "shutil",
        "pickle",
        "importlib",
        "socket",
        "ctypes",
        "pty",
        "platform",
    }

    # Built-in functions that are strictly forbidden
    DANGEROUS_BUILTINS: set[str] = {
        "eval",
        "exec",
        "compile",
        "open",
        "__import__",
        "globals",
        "locals",
        "input",
        "breakpoint",
        "getattr",
        "setattr",
        "delattr",
    }

    # Dangerous attribute calls (e.g. os.system, subprocess.call)
    DANGEROUS_ATTRS: set[str] = {
        "system",
        "popen",
        "spawn",
        "spawnl",
        "spawnle",
        "spawnlp",
        "spawnlpe",
        "spawnv",
        "spawnve",
        "spawnvp",
        "spawnvpe",
        "kill",
        "fork",
        "execl",
        "execle",
        "execlp",
        "execlpe",
        "execv",
        "execve",
        "execvp",
        "execvpe",
        "call",
        "check_call",
        "check_output",
    }

    ViolationType = Literal[
        "syntax_error", "import", "from_import", "builtin", "attribute"
    ]

    @staticmethod
    def _build_violation(
        *,
        violation_type: "SecurityValidator.ViolationType",
        name: str,
        line: int | None,
        column: int | None,
        reason: str,
        suggestion: str,
    ) -> dict[str, Any]:
        return {
            "type": violation_type,
            "name": name,
            "line": line,
            "column": column,
            "reason": reason,
            "suggestion": suggestion,
        }

    @staticmethod
    def _build_failure_detail(
        violations: list[dict[str, Any]], message: str
    ) -> dict[str, Any]:
        ordered_violations = sorted(
            violations,
            key=lambda violation: (
                violation.get("line") or 0,
                violation.get("column") or 0,
                str(violation.get("name") or ""),
            ),
        )

        count = len(ordered_violations)
        summary = f"Found {count} violation{'s' if count != 1 else ''}."

        return {
            "message": message,
            "summary": summary,
            "violations": ordered_violations,
        }

    @classmethod
    def validate(cls, script_content: str) -> tuple[bool, str | dict[str, Any]]:
        """
        Validate script content for security violations.

        Note: This is one layer of defense. Runtime sandboxing is still required.

        Args:
            script_content: The Python script source code to validate.

        Returns:
            Tuple of (is_safe, detail):
            - On success: (True, "Passed")
            - On failure: (False, dict with message/summary/violations)
        """
        try:
            tree = ast.parse(script_content)
        except SyntaxError as e:
            violation = cls._build_violation(
                violation_type="syntax_error",
                name="syntax",
                line=e.lineno,
                column=e.offset,
                reason="Python syntax is invalid.",
                suggestion="Fix the syntax error and try saving again.",
            )
            return False, cls._build_failure_detail(
                [violation],
                f"Syntax Error: {e.msg} (line {e.lineno})",
            )
        except Exception as e:
            violation = cls._build_violation(
                violation_type="syntax_error",
                name="parse_error",
                line=None,
                column=None,
                reason=str(e),
                suggestion="Check the script for syntax or encoding issues.",
            )
            return False, cls._build_failure_detail(
                [violation], f"Parse Error: {e}"
            )

        violations: list[dict[str, Any]] = []

        for node in ast.walk(tree):
            # Check imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    base_module = alias.name.split(".")[0]
                    if base_module in cls.DANGEROUS_IMPORTS:
                        violations.append(
                            cls._build_violation(
                                violation_type="import",
                                name=base_module,
                                line=getattr(node, "lineno", None),
                                column=getattr(node, "col_offset", None),
                                reason="Direct system access is restricted for security.",
                                suggestion="Use safe libraries like 'netmiko' or 'napalm'.",
                            )
                        )

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    base_module = node.module.split(".")[0]
                    if base_module in cls.DANGEROUS_IMPORTS:
                        violations.append(
                            cls._build_violation(
                                violation_type="from_import",
                                name=base_module,
                                line=getattr(node, "lineno", None),
                                column=getattr(node, "col_offset", None),
                                reason="Direct system access is restricted for security.",
                                suggestion="Use safe libraries like 'netmiko' or 'napalm'.",
                            )
                        )

            # Check function calls
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id in cls.DANGEROUS_BUILTINS:
                        violations.append(
                            cls._build_violation(
                                violation_type="builtin",
                                name=node.func.id,
                                line=getattr(node, "lineno", None),
                                column=getattr(node, "col_offset", None),
                                reason="Dynamic execution and system access are restricted.",
                                suggestion=(
                                    "Use standard Python logic without dynamic execution."
                                ),
                            )
                        )

                # Check for obfuscated calls like getattr(os, 'system')
                elif isinstance(node.func, ast.Attribute):
                    if node.func.attr in cls.DANGEROUS_ATTRS:
                        violations.append(
                            cls._build_violation(
                                violation_type="attribute",
                                name=node.func.attr,
                                line=getattr(node, "lineno", None),
                                column=getattr(node, "col_offset", None),
                                reason="Direct command execution is restricted for security.",
                                suggestion=(
                                    "Use approved automation libraries instead of system calls."
                                ),
                            )
                        )

        if violations:
            return False, cls._build_failure_detail(
                violations, "Script contains forbidden Python usage."
            )

        return True, "Passed"
