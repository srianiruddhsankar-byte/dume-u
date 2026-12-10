"""Bridge Notifier (U-014, U-016).

Sends out-of-band Web Push alerts to the installed dashboard app (P-006) so DUM-E
and U can warn the user even when Jarvis itself is down or degraded. Built in step 36.
"""


def send_alert(
    title: str,
    message: str,
    priority: str = "default",
    vapid_private_key_env: str = "VAPID_PRIVATE_KEY",
    subscriptions_env: str = "WEB_PUSH_SUBSCRIPTIONS",
) -> bool:
    """Send a push notification via an external alert provider."""
    raise NotImplementedError("Push notification delivery not implemented yet.")
