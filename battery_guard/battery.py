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
        return {
            "percent": int(battery.percent),
            "charging": battery.power_plugged,
            "secs_left": battery.secsleft if battery.secsleft != psutil.POWER_TIME_UNLIMITED else None,
        }
    except Exception:
        # Fallback if psutil fails or is unsupported on the platform
        return None

