def send_notification(title: str, message: str) -> None:
    try:
        from plyer import notification
        notification.notify(title=title, message=message, app_name="BatteryGuard", timeout=10)
    except Exception:
        print(f"[{title}] {message}")
