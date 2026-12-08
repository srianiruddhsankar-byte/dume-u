"""Bridge Notifier (U-014, U-016).

Sends out-of-band push alerts (e.g., via ntfy) so DUM-E and U can warn
the user even when Jarvis itself is down or degraded.
"""


def send_alert(
    title: str,
    message: str,
    priority: str = "default",
    topic_env: str = "DUME_NTFY_TOPIC",
    server_url: str = "https://ntfy.sh",
) -> bool:
    """Send a push notification via an external alert provider."""
    raise NotImplementedError("Push notification delivery not implemented yet.")
