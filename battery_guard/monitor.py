import time
from .battery import get_battery_status
from .config import load_config
from .alarm import trigger_alarm_async
from .notify import send_notification


class BatteryMonitor:
    def __init__(self):
        self._alarmed = False
        self._was_charging = False

    def run(self):
        print("BatteryGuard running (Ctrl+C to stop)")
        print("Monitors only while charging. Light power when idle.\n")
        while True:
            cfg = load_config()
            status = get_battery_status()
            if status is None:
                print("No battery detected. Retrying in 60s...")
                time.sleep(60)
                continue

            pct = status["percent"]
            charging = status["charging"]

            if charging:
                if not self._was_charging:
                    send_notification(
                        "BatteryGuard Active",
                        f"Charging detected. Alarm at {cfg['threshold']}%",
                    )
                    self._alarmed = False
                self._was_charging = True
                print(f"[charging] {pct}% | threshold {cfg['threshold']}%")

                if pct >= cfg["threshold"] and not self._alarmed:
                    msg = f"Battery at {pct}%! Unplug to protect battery health."
                    if cfg["alarm_enabled"]:
                        trigger_alarm_async(msg)
                    send_notification("BatteryGuard - Unplug Now!", msg)
                    self._alarmed = True

                time.sleep(cfg["poll_charging_sec"])
            else:
                if self._was_charging:
                    print(f"[idle] Unplugged at {pct}%")
                    self._was_charging = False
                    self._alarmed = False
                time.sleep(cfg["poll_idle_sec"])
