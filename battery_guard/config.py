import json
import os

DEFAULT_THRESHOLD = 95
DEFAULT_POLL_CHARGING_SEC = 15
DEFAULT_POLL_IDLE_SEC = 60
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".battery-guard")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")


def load_config() -> dict:
    defaults = {
        "threshold": DEFAULT_THRESHOLD,
        "poll_charging_sec": DEFAULT_POLL_CHARGING_SEC,
        "poll_idle_sec": DEFAULT_POLL_IDLE_SEC,
        "alarm_enabled": True,
    }
    if not os.path.exists(CONFIG_PATH):
        return defaults
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {**defaults, **data}
    except (json.JSONDecodeError, OSError):
        return defaults


def save_config(config: dict) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
