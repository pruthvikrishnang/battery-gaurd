import json
import os

DEFAULT_THRESHOLD = 95
DEFAULT_POLL_CHARGING_SEC = 15
DEFAULT_POLL_IDLE_SEC = 300  # 5 minutes idle poll to optimize power usage when not charging
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".battery-guard")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")


def _parse_bool(val) -> bool:
    if isinstance(val, str):
        return val.lower() in ("true", "1", "yes", "on")
    return bool(val)


def load_config() -> dict:
    """Load configuration from disk, falling back to safe defaults on failure or missing file."""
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
        
        # Merge and sanitize
        config = {**defaults, **data}
        
        # Validation checks
        config["threshold"] = max(1, min(100, int(config.get("threshold", DEFAULT_THRESHOLD))))
        config["poll_charging_sec"] = max(1, int(config.get("poll_charging_sec", DEFAULT_POLL_CHARGING_SEC)))
        config["poll_idle_sec"] = max(5, int(config.get("poll_idle_sec", DEFAULT_POLL_IDLE_SEC)))
        config["alarm_enabled"] = _parse_bool(config.get("alarm_enabled", True))
        
        return config
    except (json.JSONDecodeError, OSError, ValueError, TypeError):
        return defaults


def save_config(config: dict) -> None:
    """Validate and save configuration to disk, ensuring directory structure exists."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    
    # Validate structure before saving
    sanitized = {
        "threshold": max(1, min(100, int(config.get("threshold", DEFAULT_THRESHOLD)))),
        "poll_charging_sec": max(1, int(config.get("poll_charging_sec", DEFAULT_POLL_CHARGING_SEC))),
        "poll_idle_sec": max(5, int(config.get("poll_idle_sec", DEFAULT_POLL_IDLE_SEC))),
        "alarm_enabled": _parse_bool(config.get("alarm_enabled", True)),
    }
    
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(sanitized, f, indent=2)


