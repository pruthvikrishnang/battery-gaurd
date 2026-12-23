import argparse
import sys

from battery_guard import config as config_module
from battery_guard.config import load_config, parse_bool_strict, save_config
from battery_guard.monitor import BatteryMonitor


def cmd_run():
    BatteryMonitor().run()


def cmd_status():
    from battery_guard.battery import get_battery_status
    s = get_battery_status()
    if not s:
        print("No battery found.")
        return
    charging_display = "Unknown" if s["charging"] is None else s["charging"]
    print(f"Battery: {s['percent']}% | Charging: {charging_display}")


def cmd_config(args):
    cfg = load_config()
    updated = any(
        val is not None
        for val in (args.threshold, args.poll_charging, args.poll_idle, args.alarm)
    )
    if not updated:
        print(f"Current config ({config_module.CONFIG_PATH}):")
        for k, v in cfg.items():
            print(f"  {k}: {v}")
        return

    if args.threshold is not None:
        clamped = max(1, min(100, args.threshold))
        if clamped != args.threshold:
            print(f"Note: threshold clamped from {args.threshold} to {clamped} (valid range: 1-100).")
        cfg["threshold"] = clamped
    if args.poll_charging is not None:
        clamped = max(1, args.poll_charging)
        if clamped != args.poll_charging:
            print(f"Note: poll_charging_sec clamped from {args.poll_charging} to {clamped} (minimum: 1).")
        cfg["poll_charging_sec"] = clamped
    if args.poll_idle is not None:
        clamped = max(5, args.poll_idle)
        if clamped != args.poll_idle:
            print(f"Note: poll_idle_sec clamped from {args.poll_idle} to {clamped} (minimum: 5).")
        cfg["poll_idle_sec"] = clamped
    if args.alarm is not None:
        try:
            cfg["alarm_enabled"] = parse_bool_strict(args.alarm)
        except ValueError:
            print(
                f"Error: invalid --alarm value {args.alarm!r}. Use true/false (or yes/no, on/off, 1/0).",
                file=sys.stderr,
            )
            sys.exit(2)

    save_config(cfg)
    print(f"Config saved to {config_module.CONFIG_PATH}")
    for k, v in cfg.items():
        print(f"  {k}: {v}")


def cmd_test_alarm():
    from battery_guard.alarm import trigger_alarm_async, stop_alarm
    from battery_guard.notify import send_notification
    import time

    print("Testing Notification and Alarm Sound...")
    notified = send_notification("BatteryGuard Test", "Testing notification and sound systems...")
    if not notified:
        print("Note: Desktop notification unavailable; fell back to console output.")
    trigger_alarm_async("TEST ALARM - Silencing automatically in 5 seconds.")

    try:
        time.sleep(5)
    except KeyboardInterrupt:
        print("\nTest interrupted.")
    finally:
        stop_alarm()
    print("Test complete.")


def main():
    parser = argparse.ArgumentParser(
        description="BatteryGuard - Prevent battery overcharging and optimize battery health"
    )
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
