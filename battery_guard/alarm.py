import platform
import threading
import time


def _beep_windows():
    try:
        import winsound
        for _ in range(5):
            winsound.Beep(1000, 400)
            time.sleep(0.15)
    except Exception:
        print("\a\a\a\a\a")


def _beep_unix():
    for _ in range(5):
        print("\a", end="", flush=True)
        time.sleep(0.3)


def trigger_alarm(message: str) -> None:
    print(f"\n{'='*50}")
    print(f"  ALARM: {message}")
    print(f"{'='*50}\n")
    if platform.system() == "Windows":
        _beep_windows()
    else:
        _beep_unix()


def trigger_alarm_async(message: str) -> None:
    threading.Thread(target=trigger_alarm, args=(message,), daemon=True).start()
