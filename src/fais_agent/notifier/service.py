"""Orchestrates the Telegram Notification Assistant: loads config/secrets,
builds messages, and sends them - guaranteed never to raise, so a Telegram
outage or misconfiguration can never crash the daily report run.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from ..manual_review import storage as manual_review_storage
from ..manual_review.models import ManualReviewDossier
from ..scorer.models import OpportunityScore
from .config import DEFAULT_ENV_PATH, DEFAULT_NOTIFICATIONS_CONFIG_PATH, load_telegram_config
from .formatter import (
    MANUAL_REVIEW_ALERT_MIN_SCORE,
    build_manual_review_alert_message,
    build_summary_message,
)
from .telegram_client import send_telegram_message


@dataclass(frozen=True)
class NotificationResult:
    sent: bool
    reason: str


def _send_text(text: str, config_path: Path, env_path: Path) -> NotificationResult:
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

        send_telegram_message(telegram_config.bot_token, telegram_config.chat_id, text)
        return NotificationResult(sent=True, reason="Sent.")

    except Exception as exc:  # noqa: BLE001 - a failed notification must never crash the pipeline
        return NotificationResult(sent=False, reason=f"Telegram notification failed: {exc}")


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
    message = build_summary_message(
        report_date=report_date,
        total_scanned=total_scanned,
        matched_count=matched_count,
        high_priority_count=high_priority_count,
        manual_review_dossiers=manual_review_dossiers,
        top_scores=top_scores,
        report_path=report_path,
    )
    return _send_text(message, config_path, env_path)


def send_manual_review_alert(
    dossier: ManualReviewDossier,
    config_path: Path = DEFAULT_NOTIFICATIONS_CONFIG_PATH,
    env_path: Path = DEFAULT_ENV_PATH,
) -> NotificationResult:
    """Sends the immediate per-tender alert for one high-scoring Manual
    Review tender (see notifier/formatter.py's build_manual_review_alert_message
    for the exact format and why it's separate from the daily digest).
    """
    message = build_manual_review_alert_message(dossier)
    return _send_text(message, config_path, env_path)


def send_manual_review_alerts(
    manual_review_dossiers: list[ManualReviewDossier],
    analyses_dir: Path = manual_review_storage.DEFAULT_ANALYSES_DIR,
    min_score: int = MANUAL_REVIEW_ALERT_MIN_SCORE,
    config_path: Path = DEFAULT_NOTIFICATIONS_CONFIG_PATH,
    env_path: Path = DEFAULT_ENV_PATH,
) -> list[NotificationResult]:
    """Sends a per-tender alert for every Manual Review dossier scoring at
    or above min_score - skipping any tender that already has a real
    DocumentAnalysis on file (i.e. its documents have already been
    downloaded and processed, via uploads/ or analyze_uploaded_pdf(), so
    nagging the user to download it again would be noise, not help).
    """
    results = []
    for dossier in manual_review_dossiers:
        if dossier.checklist.winning_probability < min_score:
            continue
        if manual_review_storage.analysis_exists(dossier.tender_ref, analyses_dir):
            continue
        results.append(send_manual_review_alert(dossier, config_path=config_path, env_path=env_path))
    return results
