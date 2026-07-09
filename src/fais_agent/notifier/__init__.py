"""Telegram Notification Assistant: sends a short summary to Telegram after
each daily report is generated. Disabled by default (config/notifications.yaml)
and safe to leave misconfigured - it never raises.
"""

from .config import TelegramConfig, load_telegram_config
from .formatter import build_daily_digest_messages, build_test_message
from .service import NotificationResult, send_daily_report_notification
from .telegram_client import TelegramAPIError, get_chat, get_me, send_telegram_message
from .wizard import WizardResult, WizardStep, run_setup_wizard

__all__ = [
    "TelegramConfig",
    "load_telegram_config",
    "build_daily_digest_messages",
    "build_test_message",
    "NotificationResult",
    "send_daily_report_notification",
    "TelegramAPIError",
    "get_chat",
    "get_me",
    "send_telegram_message",
    "WizardResult",
    "WizardStep",
    "run_setup_wizard",
]
