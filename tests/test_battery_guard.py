import unittest
import os
import shutil
import time
from unittest.mock import patch

# Import battery_guard modules
from battery_guard import config, battery, alarm, monitor
from battery_guard.config import load_config, save_config, CONFIG_PATH
from battery_guard.battery import get_battery_status
from battery_guard.alarm import trigger_alarm_async, stop_alarm, is_alarm_ringing
import battery_guard.notify as notify
import battery_guard.battery as battery_module


class TestBatteryGuard(unittest.TestCase):
    def setUp(self):
        # Backup existing config file if present
        self.config_backup_path = CONFIG_PATH + ".bak"
        if os.path.exists(CONFIG_PATH):
            try:
                shutil.copy2(CONFIG_PATH, self.config_backup_path)
                os.remove(CONFIG_PATH)
            except OSError:
                pass
        
        # Reset mocks/hooks
        battery_module._mock_status = None
        notify._test_callback = None
        stop_alarm()

    def tearDown(self):
        # Restore configuration backup
        if os.path.exists(CONFIG_PATH):
            try:
                os.remove(CONFIG_PATH)
            except OSError:
                pass
        if os.path.exists(self.config_backup_path):
            try:
                shutil.copy2(self.config_backup_path, CONFIG_PATH)
                os.remove(self.config_backup_path)
            except OSError:
                pass
            
        battery_module._mock_status = None
        notify._test_callback = None
        stop_alarm()

    def test_config_load_defaults(self):
        # Load when file doesn't exist
        cfg = load_config()
        self.assertEqual(cfg["threshold"], config.DEFAULT_THRESHOLD)
        self.assertEqual(cfg["poll_charging_sec"], config.DEFAULT_POLL_CHARGING_SEC)
        self.assertEqual(cfg["poll_idle_sec"], config.DEFAULT_POLL_IDLE_SEC)
        self.assertTrue(cfg["alarm_enabled"])

    def test_config_save_and_load(self):
        new_cfg = {
            "threshold": 90,
            "poll_charging_sec": 10,
            "poll_idle_sec": 120,
            "alarm_enabled": False
        }
        save_config(new_cfg)
        loaded = load_config()
        self.assertEqual(loaded["threshold"], 90)
        self.assertEqual(loaded["poll_charging_sec"], 10)
        self.assertEqual(loaded["poll_idle_sec"], 120)
        self.assertFalse(loaded["alarm_enabled"])

    def test_config_validation(self):
        invalid_cfg = {
            "threshold": 150,  # exceeds max 100
            "poll_charging_sec": -5,  # below min 1
            "poll_idle_sec": 2,  # below min 5
            "alarm_enabled": "false"  # string, should cast to bool
        }
        save_config(invalid_cfg)
        loaded = load_config()
        self.assertEqual(loaded["threshold"], 100)
        self.assertEqual(loaded["poll_charging_sec"], 1)
        self.assertEqual(loaded["poll_idle_sec"], 5)
        self.assertFalse(loaded["alarm_enabled"])

    def test_battery_mock_status(self):
        mock_data = {"percent": 88, "charging": True, "secs_left": 1200}
        battery_module._mock_status = mock_data
        status = get_battery_status()
        self.assertEqual(status, mock_data)

    def test_alarm_manager(self):
        self.assertFalse(is_alarm_ringing())
        # Run alarm (async, repeating)
        trigger_alarm_async("Testing alarm manager functionality")
        time.sleep(0.5)
        self.assertTrue(is_alarm_ringing())
        stop_alarm()
        time.sleep(0.5)
        self.assertFalse(is_alarm_ringing())

    @patch("time.sleep", return_value=None)
    @patch("battery_guard.monitor.get_battery_status")
    def test_monitor_loop_logic(self, mock_get_status, mock_sleep):
        # Set up notification callback tracker
        notifications_received = []
        def on_notify(title, msg):
            notifications_received.append((title, msg))
        notify._test_callback = on_notify

        # Config mock
        save_config({"threshold": 95, "poll_charging_sec": 1, "poll_idle_sec": 5})

        bm = monitor.BatteryMonitor()
        
        # Custom generator for get_battery_status to test transitions
        states = [
            {"percent": 90, "charging": True, "secs_left": None},   # Step 1: Charging, below threshold
            {"percent": 96, "charging": True, "secs_left": None},   # Step 2: Charging, exceeds threshold -> alarm
            {"percent": 95, "charging": False, "secs_left": None},  # Step 3: Unplugged -> silence alarm
        ]
        
        call_idx = 0
        def side_effect_battery():
            nonlocal call_idx
            if call_idx >= len(states):
                bm.running = False
                return None
            res = states[call_idx]
            call_idx += 1
            return res
            
        mock_get_status.side_effect = side_effect_battery
        
        # Trigger run
        bm.run()
        
        # Check alarm was triggered and then silenced when unplugged
        # Step 2 should have triggered notification and alarm
        self.assertTrue(any("Unplug Now" in n[0] for n in notifications_received))
        # Alarm should be stopped now because the last step was unplugged (charging=False)
        self.assertFalse(is_alarm_ringing())



if __name__ == "__main__":
    unittest.main()
