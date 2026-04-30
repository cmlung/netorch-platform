import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ValidationResult:
    """Result of an execution validation."""

    is_valid: bool
    reason: str | None = None
    warnings: list[str] = field(default_factory=list)


class ExecutionValidator(ABC):
    """Abstract base class for execution validators."""

    @abstractmethod
    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        """
        Validate the execution result.

        Args:
            output: Standard output from the execution
            error: Standard error from the execution
            return_code: Return code from the process

        Returns:
            ValidationResult: The validation result
        """
        pass


class DefaultValidator(ExecutionValidator):
    """Default validator that checks return code only."""

    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        if return_code != 0:
            return ValidationResult(
                is_valid=False, reason=f"Process exited with return code {return_code}", warnings=[]
            )
        return ValidationResult(is_valid=True)


class CiscoValidator(ExecutionValidator):
    """Validator for Cisco IOS/NX-OS devices."""

    ERROR_PATTERNS = [
        r"% ?Error",
        r"% ?Invalid input",
        r"% ?Incomplete command",
        r"% ?Ambiguous command",
        r"% ?Bad secrets",
        r"% ?Connection refused",
        r"% ?Connection timed out",
        r"% ?Authentication failed",
        r"% ?Authorization failed",
    ]

    WARNING_PATTERNS = [
        r"% ?Warning",
    ]

    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        # First check return code (system level failure)
        if return_code != 0:
            return ValidationResult(
                is_valid=False, reason=f"Process exited with return code {return_code}", warnings=[]
            )

        # Check for CLI errors in output
        combined_output = (output or "") + "\n" + (error or "")

        for pattern in self.ERROR_PATTERNS:
            if re.search(pattern, combined_output, re.IGNORECASE):
                return ValidationResult(
                    is_valid=False, reason=f"Detected error pattern: {pattern}", warnings=[]
                )

        # Check for warnings
        warnings = []
        for pattern in self.WARNING_PATTERNS:
            if re.search(pattern, combined_output, re.IGNORECASE):
                warnings.append(f"Detected warning pattern: {pattern}")

        return ValidationResult(is_valid=True, warnings=warnings)


class AristaValidator(ExecutionValidator):
    """Validator for Arista EOS devices."""

    ERROR_PATTERNS = [
        r"% ?Error",
        r"% ?Invalid input",
        r"% ?Incomplete command",
        r"% ?Ambiguous command",
        r"% ?Unavailable command",
        r"Connection refused",
        r"Connection timed out",
    ]

    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        if return_code != 0:
            return ValidationResult(
                is_valid=False, reason=f"Process exited with return code {return_code}", warnings=[]
            )

        combined_output = (output or "") + "\n" + (error or "")

        for pattern in self.ERROR_PATTERNS:
            if re.search(pattern, combined_output, re.IGNORECASE):
                return ValidationResult(
                    is_valid=False, reason=f"Detected error pattern: {pattern}", warnings=[]
                )

        return ValidationResult(is_valid=True)


class MistValidator(ExecutionValidator):
    """Validator for Juniper Mist API."""

    ERROR_PATTERNS = [
        r"HTTP\s+4\d{2}",  # HTTP 4xx
        r"HTTP\s+5\d{2}",  # HTTP 5xx
        r"\"error\":",  # JSON error field
        r"\"detail\":",  # JSON detail field
    ]

    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        # Check return code first
        if return_code != 0:
            # Try to parse JSON error from stderr if possible
            try:
                import json

                if error and error.strip().startswith("{"):
                    error_json = json.loads(error)
                    if "detail" in error_json:
                        return ValidationResult(is_valid=False, reason=error_json["detail"])
                    if "message" in error_json:
                        return ValidationResult(is_valid=False, reason=error_json["message"])
            except Exception:
                pass

            return ValidationResult(
                is_valid=False, reason=f"Process exited with return code {return_code}", warnings=[]
            )

        combined_output = (output or "") + "\n" + (error or "")

        for pattern in self.ERROR_PATTERNS:
            if re.search(pattern, combined_output, re.IGNORECASE):
                return ValidationResult(
                    is_valid=False, reason=f"Detected error pattern: {pattern}", warnings=[]
                )

        return ValidationResult(is_valid=True)


class InfobloxValidator(ExecutionValidator):
    """Validator for Infoblox WAPI."""

    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        if return_code != 0:
            # Infoblox WAPI often returns JSON errors
            try:
                import json

                # Check stderr for JSON error
                if error and error.strip().startswith("{"):
                    error_data = json.loads(error)
                    if "Error" in error_data:
                        return ValidationResult(
                            is_valid=False,
                            reason=f"{error_data.get('Error')}: {error_data.get('text', '')}",
                        )
            except Exception:
                pass

            return ValidationResult(
                is_valid=False, reason=f"Process exited with return code {return_code}", warnings=[]
            )

        # Even with return code 0, check for WAPI error format in output
        # WAPI usually returns 4xx/5xx for errors which leads to non-zero RC in scripts usually,
        # but we check output just in case script prints response body
        if output and '"Error":' in output:
            return ValidationResult(is_valid=False, reason="Detected Infoblox WAPI Error in output")

        return ValidationResult(is_valid=True)


class BindValidator(ExecutionValidator):
    """Validator for BIND DNS (rndc/named)."""

    ERROR_PATTERNS = [
        r"rndc:\s*connect\s*failed",
        r"syntax\s*error",
        r"reload\s*failed",
        r"permission\s*denied",
        r"bad\s*auth",
        r"connection\s*refused",
        r"end\s*of\s*file",
    ]

    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        if return_code != 0:
            # Check stderr for specific BIND errors to give better reason
            combined_output = (output or "") + "\n" + (error or "")
            for pattern in self.ERROR_PATTERNS:
                match = re.search(pattern, combined_output, re.IGNORECASE)
                if match:
                    return ValidationResult(is_valid=False, reason=f"BIND Error: {match.group(0)}")

            return ValidationResult(
                is_valid=False, reason=f"Process exited with return code {return_code}"
            )

        # Check patterns even on success (sometimes rndc might print warning but exit 0?)
        # Usually rndc exits non-zero on failure, but good to be safe
        combined_output = (output or "") + "\n" + (error or "")
        for pattern in self.ERROR_PATTERNS:
            if re.search(pattern, combined_output, re.IGNORECASE):
                return ValidationResult(is_valid=False, reason=f"Detected error pattern: {pattern}")

        return ValidationResult(is_valid=True)


class MerakiValidator(ExecutionValidator):
    """Validator for Meraki Dashboard API."""

    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        # Meraki SDK prints errors to stderr
        if return_code != 0:
            # Try to parse standard Meraki SDK error format
            # meraki.exceptions.APIError: <module> > <operation> - <status> <reason>, <error_list>
            if error:
                # Check for 4xx/5xx errors
                status_match = re.search(
                    (
                        r"(\d{3})\s+("
                        r"Bad Request|Unauthorized|Forbidden|Not Found|Internal Server Error"
                        r")"
                    ),
                    error,
                )
                if status_match:
                    return ValidationResult(
                        is_valid=False, reason=f"Meraki API Error: {status_match.group(0)}"
                    )

                # Check for JSON errors in stderr (SDK often dumps response)
                try:
                    import json

                    # Look for JSON-like structure in error string
                    json_match = re.search(r"(\{.*\})", error, re.DOTALL)
                    if json_match:
                        error_json = json.loads(json_match.group(1))
                        if "errors" in error_json:
                            return ValidationResult(
                                is_valid=False,
                                reason=f"Meraki API Errors: {', '.join(error_json['errors'])}",
                            )
                except Exception:
                    pass

            return ValidationResult(
                is_valid=False, reason=f"Process exited with return code {return_code}"
            )

        return ValidationResult(is_valid=True)


class SolarWindsValidator(ExecutionValidator):
    """Validator for SolarWinds Orion SDK (SWIS)."""

    def validate(self, output: str, error: str, return_code: int) -> ValidationResult:
        if return_code != 0:
            combined_output = (output or "") + "\n" + (error or "")

            # Check for common SWIS/Connection errors
            if "Connect failed" in combined_output:
                return ValidationResult(is_valid=False, reason="SolarWinds Connection Failed")
            if "Access Denied" in combined_output or "403" in combined_output:
                return ValidationResult(is_valid=False, reason="SolarWinds Access Denied")

            # Check for SWQL errors
            if "SolarWinds.InformationService" in combined_output:
                # Try to extract the specific message
                match = re.search(r"Message:\s*(.*?)(?:\n|$)", combined_output)
                if match:
                    return ValidationResult(is_valid=False, reason=f"SWIS Error: {match.group(1)}")

            return ValidationResult(
                is_valid=False, reason=f"Process exited with return code {return_code}"
            )

        return ValidationResult(is_valid=True)


class ValidatorRegistry:
    """Registry for execution validators."""

    _validators: dict[str, type[ExecutionValidator]] = {
        "cisco": CiscoValidator,
        "cisco_ios": CiscoValidator,
        "cisco_nxos": CiscoValidator,
        "arista": AristaValidator,
        "arista_eos": AristaValidator,
        "mist": MistValidator,
        "infoblox": InfobloxValidator,
        "bind": BindValidator,
        "meraki": MerakiValidator,
        "solarwinds": SolarWindsValidator,
        "solarwinds_orion": SolarWindsValidator,
        "default": DefaultValidator,
    }

    @classmethod
    def register(cls, device_type: str, validator_cls: type[ExecutionValidator]):
        """Register a validator for a device type."""
        cls._validators[device_type] = validator_cls

    @classmethod
    def get_validator(cls, device_type: str) -> ExecutionValidator:
        """Get a validator instance for a device type."""
        # Normalize device type (lowercase, replace spaces/hyphens with underscores)
        if not device_type:
            return DefaultValidator()

        normalized_type = device_type.lower().replace("-", "_").replace(" ", "_")

        # Direct lookup
        if normalized_type in cls._validators:
            return cls._validators[normalized_type]()

        # Prefix matching (e.g. "cisco_ios_xe" -> "cisco")
        for key, validator_cls in cls._validators.items():
            if normalized_type.startswith(key):
                return validator_cls()

        return DefaultValidator()
