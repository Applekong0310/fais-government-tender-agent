"""Builds the short Telegram summary message for a daily report.

Plain text only (no Markdown/HTML parse_mode) - tender titles come from
government portals and can contain characters ("*", "_", "[") that would
otherwise need escaping to avoid Telegram rejecting the message.
"""

from datetime import date
from pathlib import Path

from ..scorer.models import OpportunityScore

TOP_OPPORTUNITIES_LIMIT = 3


def build_summary_message(
    report_date: date,
    total_scanned: int,
    matched_count: int,
    high_priority_count: int,
    manual_review_count: int,
    top_scores: list[OpportunityScore],
    report_path: Path,
) -> str:
    lines = [
        f"FAIS Daily Tender Report - {report_date.strftime('%d %B %Y')}",
        "",
        f"Tenders scanned: {total_scanned}",
        f"Matched tenders: {matched_count}",
        f"High priority opportunities: {high_priority_count}",
        f"Manual review required: {manual_review_count}",
        "",
    ]

    top = top_scores[:TOP_OPPORTUNITIES_LIMIT]
    if top:
        lines.append("Top opportunities:")
        for i, score in enumerate(top, start=1):
            lines.append(
                f"{i}. {score.star_rating} ({score.opportunity_score}/100) "
                f"{score.title} - {score.agency}"
            )
        lines.append("")
    else:
        lines.append("Top opportunities: none today.")
        lines.append("")

    lines.append(f"Full report: {report_path}")

    return "\n".join(lines)


TEST_MESSAGE = (
    "------------------------------------\n"
    "\U0001f916 FAIS Government Intelligence\n"
    "\n"
    "Telegram connection successful.\n"
    "\n"
    "System Status:\n"
    "\n"
    "✅ Tender Monitor\n"
    "✅ Matching Engine\n"
    "✅ Executive Report\n"
    "✅ Telegram Notification\n"
    "\n"
    "Ready for production.\n"
    "------------------------------------"
)


def build_test_message() -> str:
    """The fixed setup-wizard test message (run_test_telegram.py) - a real,
    human-checkable message a user can compare against what actually shows
    up in their Telegram chat.
    """
    return TEST_MESSAGE
