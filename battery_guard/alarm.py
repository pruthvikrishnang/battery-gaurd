from __future__ import annotations

import platform
import threading


class AlarmManager:
    """Manages a background repeating alarm that can be stopped immediately."""

    def __init__(self):
        self._stop_event: threading.Event | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @staticmethod
    def _play_once() -> None:
        if platform.system() == "Windows":
            winsound = None
            try:
                import winsound as _winsound
                winsound = _winsound
                # Play standard system hand/stop sound asynchronously so stop() can purge immediately
                winsound.PlaySound("SystemHand", winsound.SND_ALIAS | winsound.SND_ASYNC)
                return
            except (ImportError, RuntimeError, OSError):
                if winsound is not None:
                    try:
                        winsound.Beep(1000, 500)
                        return
                    except (RuntimeError, OSError):
                        pass
        # Unix/macOS or fallback beep
        print("\a", end="", flush=True)

    @staticmethod
    def _purge_windows_sound() -> None:
        if platform.system() == "Windows":
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except (ImportError, RuntimeError, OSError):
                pass

    def _ring_loop(self, message: str, stop_event: threading.Event) -> None:
        print(f"\n{'='*50}")
        print(f"  ALARM ACTIVE: {message}")
        print(f"{'='*50}\n")

        while not stop_event.is_set():
            self._play_once()
            # Wait wakes immediately when stop_event is set
            stop_event.wait(2.0)

        print(f"\n{'='*50}")
        print("  ALARM SILENCED (Device Unplugged or Stopped)")
        print(f"{'='*50}\n")

    def start(self, message: str) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return  # Already ringing
            stop_event = threading.Event()
            self._stop_event = stop_event
            thread = threading.Thread(
                target=self._ring_loop,
                args=(message, stop_event),
                daemon=True,
            )
            self._thread = thread
            thread.start()

    def stop(self) -> None:
        with self._lock:
            stop_event = self._stop_event
            thread = self._thread
            if stop_event is not None:
                stop_event.set()
            self._stop_event = None
            self._thread = None

        if stop_event is not None or thread is not None:
            self._purge_windows_sound()

        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    def is_ringing(self) -> bool:
        with self._lock:
            return (
                self._thread is not None
                and self._thread.is_alive()
                and self._stop_event is not None
                and not self._stop_event.is_set()
            )


_manager = AlarmManager()


def trigger_alarm_async(message: str) -> None:
    """Start the repeating alarm in the background."""
    _manager.start(message)


def stop_alarm() -> None:
    """Stop the repeating alarm immediately."""
    _manager.stop()


def is_alarm_ringing() -> bool:
    """Check if the alarm is currently ringing."""
    return _manager.is_ringing()
