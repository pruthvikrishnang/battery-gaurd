import platform
import threading
import time

class AlarmManager:
    """Manages a background repeating alarm that can be stopped immediately."""
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def _ring_loop(self, message: str):
        print(f"\n{'='*50}")
        print(f"  ALARM ACTIVE: {message}")
        print(f"{'='*50}\n")
        
        while not self._stop_event.is_set():
            if platform.system() == "Windows":
                try:
                    import winsound
                    # Play standard system hand/stop sound (which sounds like a premium alert alarm)
                    winsound.PlaySound("SystemHand", winsound.SND_ALIAS)
                except Exception:
                    # Fallback to beep if PlaySound is not available
                    try:
                        winsound.Beep(1000, 500)
                    except Exception:
                        print("\a", end="", flush=True)
            else:
                # Unix/macOS fallback beep
                print("\a", end="", flush=True)
            
            # Sleep in small increments to check if stop_event is set and respond quickly
            for _ in range(20):
                if self._stop_event.is_set():
                    break
                time.sleep(0.1)
                
        print(f"\n{'='*50}")
        print("  ALARM SILENCED (Device Unplugged or Stopped)")
        print(f"{'='*50}\n")

    def start(self, message: str) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return  # Already ringing
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._ring_loop, args=(message,), daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()
            self._thread = None

    def is_ringing(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()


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

