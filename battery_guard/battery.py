from __future__ import annotations

import psutil

# Hook for mocking battery status during testing
_mock_status = None


def get_battery_status() -> dict | None:
    """Get the current battery status (percentage, charging state, time remaining)."""
    if _mock_status is not None:
        return _mock_status

    try:
        battery = psutil.sensors_battery()
        if battery is None:
            return None
        secs_left = battery.secsleft
        if secs_left in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN) or (
            isinstance(secs_left, (int, float)) and secs_left < 0
        ):
            secs_left = None
        return {
            "percent": max(0, min(100, int(battery.percent))),
            "charging": battery.power_plugged,
            "secs_left": secs_left,
        }
    except Exception:
        # Fallback if psutil fails or is unsupported on the platform
        return None


