import sys
from datetime import datetime

# A hook for unit tests to inspect dispatched notifications
_test_callback = None


def send_notification(title: str, message: str) -> None:
    """Send system notification via plyer, falling back to stderr/stdout on failure."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_msg = f"[{timestamp}] [Notification] {title}: {message}"
    
    if _test_callback is not None:
        _test_callback(title, message)
        return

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
        # Fallback to printing to stdout/stderr
        print(f"{log_msg} (system notification failed: {e})", file=sys.stderr)
        return
        
    print(log_msg)

