import psutil


def get_battery_status() -> dict | None:
    battery = psutil.sensors_battery()
    if battery is None:
        return None
    return {
        "percent": int(battery.percent),
        "charging": battery.power_plugged,
        "secs_left": battery.secsleft if battery.secsleft != psutil.POWER_TIME_UNLIMITED else None,
    }
