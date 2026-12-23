import argparse
import io
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import main as cli_main
from battery_guard import battery as battery_module
from battery_guard import config as config_module
from battery_guard import monitor as monitor_module
from battery_guard import notify as notify_module
from battery_guard.alarm import AlarmManager, is_alarm_ringing, stop_alarm, trigger_alarm_async
from battery_guard.battery import get_battery_status
from battery_guard.config import get_config_mtime, load_config, parse_bool_strict, save_config


class TestBatteryGuard(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._orig_config_dir = config_module.CONFIG_DIR
        self._orig_config_path = config_module.CONFIG_PATH
        config_module.CONFIG_DIR = os.path.join(self._tmpdir.name, ".battery-guard")
        config_module.CONFIG_PATH = os.path.join(config_module.CONFIG_DIR, "config.json")

        battery_module._mock_status = None
        notify_module._test_callback = None
        stop_alarm()

    def tearDown(self):
        stop_alarm()
        battery_module._mock_status = None
        notify_module._test_callback = None
        config_module.CONFIG_DIR = self._orig_config_dir
        config_module.CONFIG_PATH = self._orig_config_path
        self._tmpdir.cleanup()

    # ------------------------------------------------------------------
    # Config tests
    # ------------------------------------------------------------------
    def test_config_load_defaults(self):
        cfg = load_config()
        self.assertEqual(cfg["threshold"], config_module.DEFAULT_THRESHOLD)
        self.assertEqual(cfg["poll_charging_sec"], config_module.DEFAULT_POLL_CHARGING_SEC)
        self.assertEqual(cfg["poll_idle_sec"], config_module.DEFAULT_POLL_IDLE_SEC)
        self.assertTrue(cfg["alarm_enabled"])
        self.assertIsNone(get_config_mtime())

    def test_config_save_and_load_atomic(self):
        new_cfg = {
            "threshold": 90,
            "poll_charging_sec": 10,
            "poll_idle_sec": 120,
            "alarm_enabled": False,
        }
        save_config(new_cfg)
        loaded = load_config()
        self.assertEqual(loaded, new_cfg)
        self.assertIsNotNone(get_config_mtime())
        # No stray temp files left behind after atomic replace
        files = os.listdir(config_module.CONFIG_DIR)
        self.assertEqual(files, ["config.json"])

    def test_config_validation_and_clamping(self):
        invalid_cfg = {
            "threshold": 150,
            "poll_charging_sec": -5,
            "poll_idle_sec": 2,
            "alarm_enabled": "false",
        }
        save_config(invalid_cfg)
        loaded = load_config()
        self.assertEqual(loaded["threshold"], 100)
        self.assertEqual(loaded["poll_charging_sec"], 1)
        self.assertEqual(loaded["poll_idle_sec"], 5)
        self.assertFalse(loaded["alarm_enabled"])

    def test_config_per_field_fallback_and_corrupt_json(self):
        os.makedirs(config_module.CONFIG_DIR, exist_ok=True)
        # One bad field should not wipe other valid fields
        with open(config_module.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"threshold": True, "poll_charging_sec": 20, "alarm_enabled": "yes"}, f)
        loaded = load_config()
        self.assertEqual(loaded["threshold"], config_module.DEFAULT_THRESHOLD)
        self.assertEqual(loaded["poll_charging_sec"], 20)
        self.assertTrue(loaded["alarm_enabled"])

        # Corrupt JSON falls back to defaults
        with open(config_module.CONFIG_PATH, "w", encoding="utf-8") as f:
            f.write("{broken json")
        self.assertEqual(load_config()["threshold"], config_module.DEFAULT_THRESHOLD)

        # Non-dict JSON falls back to defaults
        with open(config_module.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump([1, 2, 3], f)
        self.assertEqual(load_config()["threshold"], config_module.DEFAULT_THRESHOLD)

        # Non-finite float (Infinity) falls back cleanly instead of raising OverflowError
        with open(config_module.CONFIG_PATH, "w", encoding="utf-8") as f:
            f.write('{"threshold": Infinity, "poll_idle_sec": 60}')
        loaded = load_config()
        self.assertEqual(loaded["threshold"], config_module.DEFAULT_THRESHOLD)
        self.assertEqual(loaded["poll_idle_sec"], 60)

    def test_parse_bool_strict(self):
        for truthy in (True, 1, "true", "TRUE", "1", "yes", "on", " Yes "):
            self.assertTrue(parse_bool_strict(truthy))
        for falsy in (False, 0, "false", "FALSE", "0", "no", "off", " No "):
            self.assertFalse(parse_bool_strict(falsy))
        for invalid in ("flase", "maybe", "", None):
            with self.assertRaises(ValueError):
                parse_bool_strict(invalid)

    # ------------------------------------------------------------------
    # Battery tests
    # ------------------------------------------------------------------
    def test_battery_mock_status(self):
        mock_data = {"percent": 88, "charging": True, "secs_left": 1200}
        battery_module._mock_status = mock_data
        self.assertEqual(get_battery_status(), mock_data)

    def test_battery_psutil_edge_cases(self):
        import psutil

        with patch("battery_guard.battery.psutil.sensors_battery", return_value=None):
            self.assertIsNone(get_battery_status())

        with patch("battery_guard.battery.psutil.sensors_battery", side_effect=RuntimeError("boom")):
            self.assertIsNone(get_battery_status())

        unknown = SimpleNamespace(percent=104.7, power_plugged=False, secsleft=psutil.POWER_TIME_UNKNOWN)
        with patch("battery_guard.battery.psutil.sensors_battery", return_value=unknown):
            status = get_battery_status()
            self.assertEqual(status, {"percent": 100, "charging": False, "secs_left": None})

        unlimited = SimpleNamespace(percent=80.2, power_plugged=True, secsleft=psutil.POWER_TIME_UNLIMITED)
        with patch("battery_guard.battery.psutil.sensors_battery", return_value=unlimited):
            status = get_battery_status()
            self.assertEqual(status, {"percent": 80, "charging": True, "secs_left": None})

        negative = SimpleNamespace(percent=-5, power_plugged=None, secsleft=-42)
        with patch("battery_guard.battery.psutil.sensors_battery", return_value=negative):
            status = get_battery_status()
            self.assertEqual(status, {"percent": 0, "charging": None, "secs_left": None})

    # ------------------------------------------------------------------
    # Alarm tests
    # ------------------------------------------------------------------
    def test_alarm_manager_start_stop_and_restart_race(self):
        self.assertFalse(is_alarm_ringing())
        buf = io.StringIO()
        with redirect_stdout(buf):
            trigger_alarm_async("Testing alarm manager functionality")
            time.sleep(0.1)
            self.assertTrue(is_alarm_ringing())
            # Double start should be a no-op
            trigger_alarm_async("Duplicate start")
            stop_alarm()
            self.assertFalse(is_alarm_ringing())

            # Rapid restart must not leave old thread alive or racing
            mgr = AlarmManager()
            mgr.start("First")
            first_thread = mgr._thread
            time.sleep(0.05)
            mgr.stop()
            mgr.start("Second")
            second_thread = mgr._thread
            self.assertFalse(first_thread.is_alive())
            self.assertTrue(second_thread.is_alive())
            mgr.stop()
            self.assertFalse(second_thread.is_alive())

    def test_alarm_windows_async_and_purge(self):
        fake_winsound = MagicMock()
        fake_winsound.SND_ALIAS = 1
        fake_winsound.SND_ASYNC = 2
        fake_winsound.SND_PURGE = 4

        with patch("battery_guard.alarm.platform.system", return_value="Windows"), \
             patch.dict("sys.modules", {"winsound": fake_winsound}):
            mgr = AlarmManager()
            mgr._play_once()
            fake_winsound.PlaySound.assert_called_with("SystemHand", 1 | 2)

            mgr._purge_windows_sound()
            fake_winsound.PlaySound.assert_called_with(None, 4)

    # ------------------------------------------------------------------
    # Notify tests
    # ------------------------------------------------------------------
    def test_notify_callback_and_plyer(self):
        received = []
        notify_module._test_callback = lambda t, m: received.append((t, m))
        self.assertTrue(notify_module.send_notification("Title", "Body"))
        self.assertEqual(received, [("Title", "Body")])

        notify_module._test_callback = None
        fake_notification = MagicMock()
        fake_plyer = SimpleNamespace(notification=fake_notification)
        out = io.StringIO()
        with patch.dict("sys.modules", {"plyer": fake_plyer}), redirect_stdout(out):
            self.assertTrue(notify_module.send_notification("Hi", "There"))
        fake_notification.notify.assert_called_once_with(
            title="Hi", message="There", app_name="BatteryGuard", timeout=10
        )

        failing_notification = MagicMock()
        failing_notification.notify.side_effect = RuntimeError("no dbus")
        failing_plyer = SimpleNamespace(notification=failing_notification)
        err = io.StringIO()
        with patch.dict("sys.modules", {"plyer": failing_plyer}), redirect_stderr(err):
            self.assertFalse(notify_module.send_notification("Hi", "Fail"))
        self.assertIn("system notification failed: no dbus", err.getvalue())

    # ------------------------------------------------------------------
    # Monitor tests
    # ------------------------------------------------------------------
    @patch("time.sleep", return_value=None)
    @patch("battery_guard.monitor.get_battery_status")
    def test_monitor_loop_logic_and_fast_alarm_polling(self, mock_get_status, mock_sleep):
        notifications = []
        notify_module._test_callback = lambda title, msg: notifications.append((title, msg))
        save_config({"threshold": 95, "poll_charging_sec": 15, "poll_idle_sec": 5, "alarm_enabled": True})

        bm = monitor_module.BatteryMonitor()
        states = [
            {"percent": 90, "charging": True, "secs_left": None},   # Charging below threshold
            {"percent": 96, "charging": True, "secs_left": None},   # Crosses threshold -> alarm + fast 1s poll
            {"percent": 95, "charging": False, "secs_left": None},  # Unplugged -> immediate silence
        ]
        idx = 0

        def next_state():
            nonlocal idx
            if idx >= len(states):
                bm.stop()
                return None
            res = states[idx]
            idx += 1
            return res

        mock_get_status.side_effect = next_state

        with patch("battery_guard.monitor.trigger_alarm_async") as mock_trigger, \
             patch("battery_guard.monitor.stop_alarm") as mock_stop, \
             patch("battery_guard.monitor.is_alarm_ringing", return_value=False), \
             redirect_stdout(io.StringIO()):
            bm.run()

        self.assertTrue(any("BatteryGuard Active" in t for t, _ in notifications))
        self.assertTrue(any("Unplug Now" in t for t, _ in notifications))
        mock_trigger.assert_called_once()
        self.assertGreaterEqual(mock_stop.call_count, 2)
        # Step 1 slept 15 chunks (poll_charging_sec=15), Step 2 slept only 1 chunk (1s fast alarm poll),
        # Step 3 slept 5 chunks (poll_idle_sec=5).
        self.assertEqual(mock_sleep.call_count, 15 + 1 + 5)

    @patch("time.sleep", return_value=None)
    @patch("battery_guard.monitor.get_battery_status")
    def test_monitor_dynamic_alarm_mute_unmute_and_threshold_raise(self, mock_get_status, mock_sleep):
        notifications = []
        notify_module._test_callback = lambda title, msg: notifications.append((title, msg))

        bm = monitor_module.BatteryMonitor()
        cfgs = [
            {"threshold": 90, "poll_charging_sec": 5, "poll_idle_sec": 5, "alarm_enabled": True},
            {"threshold": 90, "poll_charging_sec": 5, "poll_idle_sec": 5, "alarm_enabled": False},
            {"threshold": 90, "poll_charging_sec": 5, "poll_idle_sec": 5, "alarm_enabled": True},
            {"threshold": 95, "poll_charging_sec": 5, "poll_idle_sec": 5, "alarm_enabled": True},
        ]
        ringing_states = [False, True, False, True]
        step = -1

        def fake_status():
            nonlocal step
            step += 1
            if step >= len(cfgs):
                bm.stop()
                return None
            return {"percent": 92, "charging": True, "secs_left": None}

        def fake_load_cfg():
            return cfgs[min(step + 1, len(cfgs) - 1)]

        def fake_is_ringing():
            return ringing_states[min(max(step, 0), len(ringing_states) - 1)]

        mock_get_status.side_effect = fake_status

        with patch("battery_guard.monitor.load_config", side_effect=fake_load_cfg), \
             patch("battery_guard.monitor.is_alarm_ringing", side_effect=fake_is_ringing), \
             patch("battery_guard.monitor.trigger_alarm_async") as mock_trigger, \
             patch("battery_guard.monitor.stop_alarm") as mock_stop, \
             redirect_stdout(io.StringIO()):
            # Step 0: >= threshold, alarm_enabled=True -> triggers alarm + sends Unplug Now toast
            # Step 1: alarm_enabled toggled False while ringing -> stops alarm
            # Step 2: alarm_enabled toggled True while not ringing -> restarts alarm (no duplicate toast)
            # Step 3: threshold raised above pct -> stops alarm
            # Step 4: bm.stop() -> stops alarm in finally
            bm.run()

        unplug_toasts = [t for t, _ in notifications if "Unplug Now" in t]
        self.assertEqual(len(unplug_toasts), 1)
        self.assertEqual(mock_trigger.call_count, 2)
        self.assertGreaterEqual(mock_stop.call_count, 2)

    def test_monitor_sleep_wakes_on_config_change(self):
        bm = monitor_module.BatteryMonitor()
        bm.running = True
        mtime_values = [100, 200]
        with patch("battery_guard.monitor.get_config_mtime", side_effect=mtime_values), \
             patch("time.sleep", return_value=None) as mock_sleep:
            interrupted = bm._sleep_interruptible(300, 100)
        self.assertTrue(interrupted)
        self.assertEqual(mock_sleep.call_count, 2)

    @patch("time.sleep", return_value=None)
    @patch("battery_guard.monitor.get_battery_status")
    def test_monitor_stops_alarm_on_none_and_unknown_charging(self, mock_get_status, mock_sleep):
        notify_module._test_callback = lambda title, msg: None
        save_config({"threshold": 90, "poll_charging_sec": 5, "poll_idle_sec": 5, "alarm_enabled": True})
        bm = monitor_module.BatteryMonitor()
        states = [
            {"percent": 95, "charging": True, "secs_left": None},
            {"percent": 95, "charging": None, "secs_left": None},
            {"percent": 95, "charging": True, "secs_left": None},
            None,
        ]
        idx = 0

        def next_state():
            nonlocal idx
            if idx >= len(states):
                bm.stop()
                return None
            res = states[idx]
            idx += 1
            return res

        mock_get_status.side_effect = next_state

        with patch("battery_guard.monitor.trigger_alarm_async") as mock_trigger, \
             patch("battery_guard.monitor.stop_alarm") as mock_stop, \
             patch("battery_guard.monitor.is_alarm_ringing", return_value=True), \
             redirect_stdout(io.StringIO()):
            bm.run()

        self.assertEqual(mock_trigger.call_count, 2)
        self.assertGreaterEqual(mock_stop.call_count, 2)

    # ------------------------------------------------------------------
    # CLI tests
    # ------------------------------------------------------------------
    def test_cli_status(self):
        out = io.StringIO()
        with patch("battery_guard.battery.get_battery_status", return_value=None), redirect_stdout(out):
            cli_main.cmd_status()
        self.assertIn("No battery found.", out.getvalue())

        out = io.StringIO()
        with patch(
            "battery_guard.battery.get_battery_status",
            return_value={"percent": 77, "charging": None, "secs_left": None},
        ), redirect_stdout(out):
            cli_main.cmd_status()
        self.assertIn("Battery: 77% | Charging: Unknown", out.getvalue())

    def test_cli_config_view_update_and_reject_invalid(self):
        # Viewing without flags should not create config.json
        out = io.StringIO()
        args = argparse.Namespace(threshold=None, poll_charging=None, poll_idle=None, alarm=None)
        with redirect_stdout(out):
            cli_main.cmd_config(args)
        self.assertFalse(os.path.exists(config_module.CONFIG_PATH))
        self.assertIn("Current config", out.getvalue())

        # Valid update with out-of-range threshold prints clamping note and saves
        out = io.StringIO()
        args = argparse.Namespace(threshold=120, poll_charging=10, poll_idle=300, alarm="false")
        with redirect_stdout(out):
            cli_main.cmd_config(args)
        self.assertTrue(os.path.exists(config_module.CONFIG_PATH))
        self.assertIn("clamped", out.getvalue())
        self.assertEqual(load_config()["threshold"], 100)
        self.assertFalse(load_config()["alarm_enabled"])

        # Invalid --alarm exits with code 2 and leaves config unchanged
        err = io.StringIO()
        args = argparse.Namespace(threshold=None, poll_charging=None, poll_idle=None, alarm="flase")
        with redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
            cli_main.cmd_config(args)
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("invalid --alarm value", err.getvalue())

    def test_cli_test_alarm_stops_on_interrupt(self):
        with patch("battery_guard.notify.send_notification", return_value=False), \
             patch("battery_guard.alarm.trigger_alarm_async") as mock_trigger, \
             patch("battery_guard.alarm.stop_alarm") as mock_stop, \
             patch("time.sleep", side_effect=KeyboardInterrupt), \
             redirect_stdout(io.StringIO()):
            cli_main.cmd_test_alarm()
        mock_trigger.assert_called_once()
        mock_stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
