import time
from .battery import get_battery_status
from .config import load_config
from .alarm import trigger_alarm_async, stop_alarm
from .notify import send_notification


class BatteryMonitor:
    """Monitors the battery percentage and triggers/silences alarms according to charging state."""
    def __init__(self):
        self._alarmed = False
        self._was_charging = False
        self.running = False

    def run(self):
        """Run the monitoring loop. Stops on KeyboardInterrupt or if self.running is set to False."""
        self.running = True
        print("BatteryGuard running (Press Ctrl+C to stop)")
        print("Monitors battery status in the background. Ultra-low power when unplugged.\n")
        
        try:
            while self.running:
                cfg = load_config()
                status = get_battery_status()
                if status is None:
                    print("No battery detected. Retrying in 60 seconds...")
                    time.sleep(60)
                    continue

                pct = status["percent"]
                charging = status["charging"]

                if charging:
                    if not self._was_charging:
                        send_notification(
                            "BatteryGuard Active",
                            f"Charging detected. Alarm threshold set to {cfg['threshold']}%",
                        )
                        self._alarmed = False
                    self._was_charging = True
                    print(f"[Charging] {pct}% | Threshold {cfg['threshold']}%")

                    if pct >= cfg["threshold"]:
                        if not self._alarmed:
                            msg = f"Battery at {pct}%! Unplug the charger to preserve battery health."
                            if cfg["alarm_enabled"]:
                                trigger_alarm_async(msg)
                            send_notification("BatteryGuard - Unplug Now!", msg)
                            self._alarmed = True
                    else:
                        # If battery drops below threshold while charging (e.g. threshold was increased)
                        if self._alarmed:
                            stop_alarm()
                            self._alarmed = False

                    time.sleep(cfg["poll_charging_sec"])
                else:
                    if self._was_charging:
                        print(f"[Idle] Charger unplugged at {pct}%")
                        self._was_charging = False
                        self._alarmed = False
                    
                    # Ensure alarm is stopped if device is unplugged
                    stop_alarm()
                    
                    # Sleep in smaller chunks to allow prompt response if self.running is set to False
                    poll_time = cfg["poll_idle_sec"]
                    for _ in range(max(1, int(poll_time))):
                        if not self.running:
                            break
                        time.sleep(1.0)
        except KeyboardInterrupt:
            print("\nShutting down BatteryGuard...")
        finally:
            self.running = False
            stop_alarm()
            print("BatteryGuard stopped.")

