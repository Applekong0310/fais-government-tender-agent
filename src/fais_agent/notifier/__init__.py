"""Telegram Notification Assistant: sends a short summary to Telegram after
each daily report is generated. Disabled by default (config/notifications.yaml)
and safe to leave misconfigured - it never raises.
"""

from .config import TelegramConfig, load_telegram_config
from .formatter import build_summary_message
from .service import NotificationResult, send_daily_report_notification
from .telegram_client import send_telegram_message

__all__ = [
    "TelegramConfig",
    "load_telegram_config",
    "build_summary_message",
    "NotificationResult",
    "send_daily_report_notification",
    "send_telegram_message",
]
