"""Shared canonical region constants and normalization helpers."""

REGION_AP = "AP"
REGION_CHINA = "CHINA"
REGION_NA = "NA"
REGION_EMEA = "EMEA"
REGION_LA = "LA"

CANONICAL_REGIONS = (
    REGION_AP,
    REGION_CHINA,
    REGION_NA,
    REGION_EMEA,
)

REGION_ALIASES: dict[str, str] = {
    REGION_LA: REGION_NA,
}


def normalize_region(region: str | None) -> str | None:
    """Normalize legacy internal region values to canonical region codes."""
    if region is None:
        return None

    normalized = region.upper()
    return REGION_ALIASES.get(normalized, normalized)
