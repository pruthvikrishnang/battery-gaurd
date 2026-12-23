from __future__ import annotations

import time

from .alarm import is_alarm_ringing, stop_alarm, trigger_alarm_async
from .battery import get_battery_status
from .config import get_config_mtime, load_config
from .notify import send_notification

NO_BATTERY_RETRY_SEC = 60
ALARM_CHECK_INTERVAL_SEC = 1.0


class BatteryMonitor:
    """Monitors the battery percentage and triggers/silences alarms according to charging state."""

    def __init__(self):
        self._alarmed = False
        self._was_charging = False
        self.running = False

    def stop(self) -> None:
        """Signal the monitor loop to stop."""
        self.running = False

    def _sleep_interruptible(self, seconds: float, initial_mtime: int | None) -> bool:
        """Sleep up to `seconds`, waking early if stopped or config changes.

        Returns True if woken early.
        """
        remaining = max(0.0, float(seconds))
        while remaining > 0 and self.running:
            step = min(1.0, remaining)
            time.sleep(step)
            remaining -= step
            if not self.running:
                return True
            if get_config_mtime() != initial_mtime:
                return True
        return not self.running

    def run(self) -> None:
        """Run the monitoring loop. Stops on KeyboardInterrupt or if self.running is set to False."""
        self.running = True
        print("BatteryGuard running (Press Ctrl+C to stop)")
        print("Monitors battery status in the background. Ultra-low power when unplugged.\n")

        try:
            while self.running:
                cfg_mtime = get_config_mtime()
                cfg = load_config()
                status = get_battery_status()
                if status is None:
                    if self._alarmed or is_alarm_ringing():
                        stop_alarm()
                        self._alarmed = False
                    self._was_charging = False
                    print(f"No battery detected. Retrying in {NO_BATTERY_RETRY_SEC} seconds...")
                    self._sleep_interruptible(NO_BATTERY_RETRY_SEC, cfg_mtime)
                    continue

                pct = status["percent"]
                charging = status["charging"]

                if charging is True:
                    if not self._was_charging:
                        if pct < cfg["threshold"]:
                            send_notification(
                                "BatteryGuard Active",
                                f"Charging detected. Alarm threshold set to {cfg['threshold']}%",
                            )
                        self._alarmed = False
                    self._was_charging = True
                    print(f"[Charging] {pct}% | Threshold {cfg['threshold']}%")

                    if pct >= cfg["threshold"]:
                        msg = f"Battery at {pct}%! Unplug the charger to preserve battery health."
                        if not self._alarmed:
                            if cfg["alarm_enabled"]:
                                trigger_alarm_async(msg)
                            send_notification("BatteryGuard - Unplug Now!", msg)
                            self._alarmed = True
                        elif not cfg["alarm_enabled"] and is_alarm_ringing():
                            # Dynamic mute while alarm is active
                            stop_alarm()
                        elif cfg["alarm_enabled"] and not is_alarm_ringing():
                            # Dynamic unmute while still at/above threshold
                            trigger_alarm_async(msg)
                    else:
                        # Battery dropped below threshold while charging (e.g. threshold was raised)
                        if self._alarmed or is_alarm_ringing():
                            stop_alarm()
                            self._alarmed = False

                    # Poll quickly while alarm is ringing so unplugging silences it within ~1s
                    sleep_sec = (
                        min(ALARM_CHECK_INTERVAL_SEC, cfg["poll_charging_sec"])
                        if self._alarmed and cfg["alarm_enabled"]
                        else cfg["poll_charging_sec"]
                    )
                    self._sleep_interruptible(sleep_sec, cfg_mtime)
                else:
                    if self._was_charging:
                        if charging is False:
                            print(f"[Idle] Charger unplugged at {pct}%")
                        else:
                            print(f"[Idle] Charging state unknown at {pct}%")
                        self._was_charging = False
                        self._alarmed = False

                    # Ensure alarm is stopped if device is unplugged or charging state is unknown
                    stop_alarm()

                    self._sleep_interruptible(cfg["poll_idle_sec"], cfg_mtime)
        except KeyboardInterrupt:
            print("\nShutting down BatteryGuard...")
        finally:
            self.running = False
            stop_alarm()
            print("BatteryGuard stopped.")


