"""Modal prices used by the dashboard (https://modal.com/pricing), per hour."""

FUNCTION_CPU, FUNCTION_GIB = 0.0000131 * 3600, 0.00000222 * 3600
SANDBOX_CPU, SANDBOX_GIB = 0.00003942 * 3600, 0.00000667 * 3600
BROAD_REGIONS = ("us", "eu", "ap")


def region_multiplier(region: str | None) -> float:
    """Modal charges extra for a fixed region: 1.15x for a broad one, 1.75x for a narrow one."""
    if not region:
        return 1.0
    return 1.15 if region in BROAD_REGIONS else 1.75


def mc_rates(region: str | None) -> dict:
    m = region_multiplier(region)
    return {
        "flex": {"cpu": FUNCTION_CPU * m, "gib": FUNCTION_GIB * m},
        "steady": {"cpu": SANDBOX_CPU * m, "gib": SANDBOX_GIB * m},
    }
