import argparse
import sys

from battery_guard.config import load_config, save_config, CONFIG_PATH
from battery_guard.monitor import BatteryMonitor


def cmd_run():
    BatteryMonitor().run()


def cmd_status():
    from battery_guard.battery import get_battery_status
    s = get_battery_status()
    if not s:
        print("No battery found.")
        return
    print(f"Battery: {s['percent']}% | Charging: {s['charging']}")


def cmd_config(args):
    cfg = load_config()
    if args.threshold is not None:
        cfg["threshold"] = max(1, min(100, args.threshold))
    if args.poll_charging is not None:
        cfg["poll_charging_sec"] = max(1, args.poll_charging)
    if args.poll_idle is not None:
        cfg["poll_idle_sec"] = max(5, args.poll_idle)
    if args.alarm is not None:
        cfg["alarm_enabled"] = args.alarm.lower() in ("true", "1", "yes", "on")
    save_config(cfg)
    print(f"Config saved to {CONFIG_PATH}")
    for k, v in cfg.items():
        print(f"  {k}: {v}")


def cmd_test_alarm():
    from battery_guard.alarm import trigger_alarm_async, stop_alarm
    from battery_guard.notify import send_notification
    import time
    
    print("Testing Notification and Alarm Sound...")
    send_notification("BatteryGuard Test", "Testing notification and sound systems...")
    trigger_alarm_async("TEST ALARM - Silencing automatically in 5 seconds.")
    
    time.sleep(5)
    stop_alarm()
    print("Test complete.")


def main():
    parser = argparse.ArgumentParser(description="BatteryGuard - Prevent battery overcharging and optimize battery health")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("run", help="Start the background monitor")
    sub.add_parser("status", help="Show current battery status")
    sub.add_parser("test-alarm", help="Test system notifications and alarm ring")

    p_cfg = sub.add_parser("config", help="View or update monitor settings")
    p_cfg.add_argument("--threshold", type=int, help="Alarm threshold percentage (1-100, default 95)")
    p_cfg.add_argument("--poll-charging", type=int, help="Interval (seconds) between checks while charging")
    p_cfg.add_argument("--poll-idle", type=int, help="Interval (seconds) between checks when unplugged")
    p_cfg.add_argument("--alarm", type=str, help="Enable or disable audio alarm ('true'/'false')")

    args = parser.parse_args()
    if args.cmd == "run":
        cmd_run()
    elif args.cmd == "status":
        cmd_status()
    elif args.cmd == "test-alarm":
        cmd_test_alarm()
    elif args.cmd == "config":
        cmd_config(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

