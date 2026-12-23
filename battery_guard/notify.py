import sys
from datetime import datetime

# A hook for unit tests to inspect dispatched notifications
_test_callback = None


def send_notification(title: str, message: str) -> bool:
    """Send system notification via plyer, falling back to stderr on failure.

    Returns True if delivered (or handled by test callback), False on fallback.
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_msg = f"[{timestamp}] [Notification] {title}: {message}"

    if _test_callback is not None:
        _test_callback(title, message)
        return True

    # Attempt system toast notification
    try:
        from plyer import notification
        notification.notify(
            title=title,
            message=message,
            app_name="BatteryGuard",
            timeout=10
        )
    except Exception as e:
        # Fallback to printing to stderr
        print(f"{log_msg} (system notification failed: {e})", file=sys.stderr)
        return False

    print(log_msg)
    return True


