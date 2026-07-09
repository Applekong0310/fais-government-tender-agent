"""Orchestrates the Telegram Notification Assistant: loads config/secrets,
builds messages, and sends them - guaranteed never to raise, so a Telegram
outage or misconfiguration can never crash the daily report run.
"""

import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from ..awards.models import AwardResult
from ..manual_review import storage as manual_review_storage
from ..manual_review.models import ManualReviewDossier, TenderReadiness
from ..scorer.models import OpportunityScore
from .config import DEFAULT_ENV_PATH, DEFAULT_NOTIFICATIONS_CONFIG_PATH, load_telegram_config
from .formatter import (
    MANUAL_REVIEW_ALERT_MIN_SCORE,
    build_daily_digest_messages,
    build_manual_review_alert_message,
    build_pipeline_status_message,
)
from .telegram_client import send_telegram_document, send_telegram_message

# Telegram hard-rejects any single message over 4096 characters. The daily
# digest (Date/Summary/Top 5 Opportunities/Top 5 Manual Review/Award
# Intelligence/Proposal Readiness/AI Advice) routinely exceeds that, so long
# messages are split into multiple sequential sends rather than silently
# failing. _PART_PREFIX_RESERVE leaves room for the "(Part X/Y)" prefix
# added to each part so the prefixed message never itself exceeds the hard
# limit.
TELEGRAM_HARD_MAX_MESSAGE_LENGTH = 4096
_PART_PREFIX_RESERVE = 32
TELEGRAM_MAX_MESSAGE_LENGTH = TELEGRAM_HARD_MAX_MESSAGE_LENGTH - _PART_PREFIX_RESERVE
_CHUNK_SEND_DELAY_SECONDS = 0.4


@dataclass(frozen=True)
class NotificationResult:
    sent: bool
    reason: str


def _split_message(text: str, max_length: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """Splits text into Telegram-safe chunks at blank-line section
    boundaries wherever possible (never mid-word). Falls back to a hard
    slice only if a single section is, on its own, still longer than
    max_length (not expected in practice given how short each digest
    section is, but handled rather than left to crash).
    """
    if len(text) <= max_length:
        return [text]

    paragraphs = text.split("\n\n")
    chunks = []
    current = ""
    for paragraph in paragraphs:
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) <= max_length:
            current = candidate
            continue
        if current:
            chunks.append(current)
        if len(paragraph) <= max_length:
            current = paragraph
        else:
            for i in range(0, len(paragraph), max_length):
                chunks.append(paragraph[i : i + max_length])
            current = ""
    if current:
        chunks.append(current)
    return chunks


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

        chunks = _split_message(text)
        for i, chunk in enumerate(chunks, start=1):
            part_text = chunk if len(chunks) == 1 else f"(Part {i}/{len(chunks)})\n\n{chunk}"
            send_telegram_message(telegram_config.bot_token, telegram_config.chat_id, part_text)
            if i < len(chunks):
                time.sleep(_CHUNK_SEND_DELAY_SECONDS)

        if len(chunks) > 1:
            return NotificationResult(
                sent=True,
                reason=f"Sent in {len(chunks)} parts (message exceeded Telegram's 4096-character limit).",
            )
        return NotificationResult(sent=True, reason="Sent.")

    except Exception as exc:  # noqa: BLE001 - a failed notification must never crash the pipeline
        return NotificationResult(sent=False, reason=f"Telegram notification failed: {exc}")


def _send_document(
    file_path: Path, config_path: Path, env_path: Path, caption: str | None = None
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

        send_telegram_document(
            telegram_config.bot_token, telegram_config.chat_id, file_path, caption=caption
        )
        return NotificationResult(sent=True, reason="Sent.")

    except Exception as exc:  # noqa: BLE001 - a failed notification must never crash the pipeline
        return NotificationResult(sent=False, reason=f"Telegram document send failed: {exc}")


def send_daily_report_notification(
    report_date: date,
    total_scanned: int,
    matched_count: int,
    exact_match_count: int,
    ai_estimated_match_count: int,
    ignored_count: int,
    high_priority_count: int,
    manual_review_dossiers: list[ManualReviewDossier],
    top_scores: list[OpportunityScore],
    top_readiness: list[TenderReadiness],
    recent_awards: list[AwardResult],
    report_pdf_path: Path | None = None,
    report_excel_path: Path | None = None,
    config_path: Path = DEFAULT_NOTIFICATIONS_CONFIG_PATH,
    env_path: Path = DEFAULT_ENV_PATH,
) -> list[NotificationResult]:
    """Sends the full daily digest as one or more Telegram messages (see
    build_daily_digest_messages - every Manual Review tender is included,
    batched across messages rather than capped), then attaches the full
    Executive Report as a PDF document (and an Excel workbook, if one was
    generated) instead of ever sending a local file path as text - a path
    like "C:\\Users\\..." is meaningless, and exposes local machine
    details, to anyone reading it in Telegram.

    Returns one NotificationResult per message/document sent, in order, so
    callers can tell exactly which part (if any) failed. An empty
    report_pdf_path/report_excel_path is simply skipped, not an error.
    """
    messages = build_daily_digest_messages(
        report_date=report_date,
        total_scanned=total_scanned,
        matched_count=matched_count,
        exact_match_count=exact_match_count,
        ai_estimated_match_count=ai_estimated_match_count,
        ignored_count=ignored_count,
        high_priority_count=high_priority_count,
        manual_review_dossiers=manual_review_dossiers,
        top_scores=top_scores,
        top_readiness=top_readiness,
        recent_awards=recent_awards,
    )

    results = [_send_text(message, config_path, env_path) for message in messages]

    if report_pdf_path is not None and report_pdf_path.exists():
        results.append(
            _send_document(
                report_pdf_path, config_path, env_path, caption="Executive Report (PDF)"
            )
        )
    if report_excel_path is not None and report_excel_path.exists():
        results.append(
            _send_document(
                report_excel_path, config_path, env_path, caption="Executive Report (Excel)"
            )
        )

    return results


def send_pipeline_status_notification(
    success: bool,
    run_at: datetime,
    detail: str,
    config_path: Path = DEFAULT_NOTIFICATIONS_CONFIG_PATH,
    env_path: Path = DEFAULT_ENV_PATH,
) -> NotificationResult:
    """Sends a short Telegram notice about the SCHEDULED TASK's own
    success/failure - separate from send_daily_report_notification's tender
    content, and called even when the pipeline crashes before any digest
    is ever built, so a totally failed 9am run is never silent.
    """
    message = build_pipeline_status_message(success, run_at, detail)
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
