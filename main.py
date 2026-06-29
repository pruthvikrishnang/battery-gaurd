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
        cfg["poll_charging_sec"] = max(5, args.poll_charging)
    save_config(cfg)
    print(f"Config saved to {CONFIG_PATH}")
    for k, v in cfg.items():
        print(f"  {k}: {v}")


def main():
    parser = argparse.ArgumentParser(description="BatteryGuard - prevent overcharging")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("run", help="Start background monitor")
    sub.add_parser("status", help="Show current battery status")

    p_cfg = sub.add_parser("config", help="View/update settings")
    p_cfg.add_argument("--threshold", type=int, help="Alarm at this %% (default 95)")
    p_cfg.add_argument("--poll-charging", type=int, help="Seconds between checks while charging")

    args = parser.parse_args()
    if args.cmd == "run":
        cmd_run()
    elif args.cmd == "status":
        cmd_status()
    elif args.cmd == "config":
        cmd_config(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
