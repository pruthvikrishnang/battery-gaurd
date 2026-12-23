from __future__ import annotations

import json
import os
import tempfile

DEFAULT_THRESHOLD = 95
DEFAULT_POLL_CHARGING_SEC = 15
DEFAULT_POLL_IDLE_SEC = 300  # 5 minutes idle poll to optimize power usage when not charging
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".battery-guard")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")


def parse_bool_strict(val) -> bool:
    """Parse a boolean value strictly, raising ValueError for unrecognized strings."""
    if isinstance(val, bool):
        return val
    if isinstance(val, int):
        return val != 0
    if isinstance(val, str):
        normalized = val.strip().lower()
        if normalized in ("true", "1", "yes", "on"):
            return True
        if normalized in ("false", "0", "no", "off"):
            return False
    raise ValueError(f"Invalid boolean value: {val!r}")


def _parse_bool(val, default: bool = True) -> bool:
    try:
        return parse_bool_strict(val)
    except ValueError:
        return default


def _parse_clamped_int(val, default: int, min_val: int, max_val: int | None = None) -> int:
    if isinstance(val, bool):
        return default
    try:
        parsed = int(val)
    except (ValueError, TypeError, OverflowError):
        return default
    if max_val is not None:
        return max(min_val, min(max_val, parsed))
    return max(min_val, parsed)


def _default_config() -> dict:
    return {
        "threshold": DEFAULT_THRESHOLD,
        "poll_charging_sec": DEFAULT_POLL_CHARGING_SEC,
        "poll_idle_sec": DEFAULT_POLL_IDLE_SEC,
        "alarm_enabled": True,
    }


def _sanitize_config(data: dict) -> dict:
    return {
        "threshold": _parse_clamped_int(data.get("threshold", DEFAULT_THRESHOLD), DEFAULT_THRESHOLD, 1, 100),
        "poll_charging_sec": _parse_clamped_int(
            data.get("poll_charging_sec", DEFAULT_POLL_CHARGING_SEC), DEFAULT_POLL_CHARGING_SEC, 1
        ),
        "poll_idle_sec": _parse_clamped_int(
            data.get("poll_idle_sec", DEFAULT_POLL_IDLE_SEC), DEFAULT_POLL_IDLE_SEC, 5
        ),
        "alarm_enabled": _parse_bool(data.get("alarm_enabled", True), True),
    }


def get_config_mtime() -> int | None:
    """Return the config file's modification time in nanoseconds, or None if absent."""
    try:
        return os.stat(CONFIG_PATH).st_mtime_ns
    except OSError:
        return None


def load_config() -> dict:
    """Load configuration from disk, falling back to safe defaults on failure or missing file."""
    defaults = _default_config()
    if not os.path.exists(CONFIG_PATH):
        return defaults
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return defaults
        return _sanitize_config({**defaults, **data})
    except (json.JSONDecodeError, OSError, ValueError, TypeError):
        return defaults


def save_config(config: dict) -> None:
    """Validate and atomically save configuration to disk, ensuring directory structure exists."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    sanitized = _sanitize_config(config)

    fd, tmp_path = tempfile.mkstemp(prefix="config.", suffix=".tmp", dir=CONFIG_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(sanitized, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, CONFIG_PATH)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
