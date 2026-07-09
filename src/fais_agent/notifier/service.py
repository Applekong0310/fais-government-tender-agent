"""Orchestrates the Telegram Notification Assistant: loads config/secrets,
builds the summary message, and sends it - guaranteed never to raise, so a
Telegram outage or misconfiguration can never crash the daily report run.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..manual_review.models import ManualReviewDossier
from ..scorer.models import OpportunityScore
from .config import DEFAULT_ENV_PATH, DEFAULT_NOTIFICATIONS_CONFIG_PATH, load_telegram_config
from .formatter import build_summary_message
from .telegram_client import send_telegram_message


@dataclass(frozen=True)
class NotificationResult:
    sent: bool
    reason: str


def send_daily_report_notification(
    report_date: date,
    total_scanned: int,
    matched_count: int,
    high_priority_count: int,
    manual_review_dossiers: list[ManualReviewDossier],
    top_scores: list[OpportunityScore],
    report_path: Path,
    config_path: Path = DEFAULT_NOTIFICATIONS_CONFIG_PATH,
    env_path: Path = DEFAULT_ENV_PATH,
) -> NotificationResult:
    try:
        telegram_config = load_telegram_config(config_path, env_path)

        if not telegram_config.enabled:
            return NotificationResult(
                sent=False,
                reason="Telegram notifications are disabled (config/notifications.yaml).",
            )
        if not telegram_config.bot_token or not telegram_config.chat_id:
            return NotificationResult(
                sent=False,
                reason="Telegram is enabled but TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID are missing from .env.",
            )

        message = build_summary_message(
            report_date=report_date,
            total_scanned=total_scanned,
            matched_count=matched_count,
            high_priority_count=high_priority_count,
            manual_review_dossiers=manual_review_dossiers,
            top_scores=top_scores,
            report_path=report_path,
        )
        send_telegram_message(telegram_config.bot_token, telegram_config.chat_id, message)
        return NotificationResult(sent=True, reason="Sent.")

    except Exception as exc:  # noqa: BLE001 - a failed notification must never crash the pipeline
        return NotificationResult(sent=False, reason=f"Telegram notification failed: {exc}")
