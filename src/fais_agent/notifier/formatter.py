"""Builds the short Telegram summary message for a daily report.

Plain text only (no Markdown/HTML parse_mode) - tender titles come from
government portals and can contain characters ("*", "_", "[") that would
otherwise need escaping to avoid Telegram rejecting the message.
"""

from datetime import date
from pathlib import Path

from ..manual_review.models import ManualReviewDossier
from ..scorer.models import OpportunityScore

TOP_OPPORTUNITIES_LIMIT = 3
TOP_MANUAL_REVIEW_LIMIT = 5


def _format_estimated_codes(dossier: ManualReviewDossier) -> str:
    if not dossier.predicted_mof_codes:
        return "None identified"
    return ", ".join(f"{p.code} ({p.description})" for p in dossier.predicted_mof_codes)


def _format_estimated_capabilities(dossier: ManualReviewDossier) -> str:
    if not dossier.predicted_capabilities:
        return "None identified"
    return ", ".join(dossier.predicted_capabilities)


def _format_manual_review_item(index: int, dossier: ManualReviewDossier) -> str:
    return (
        f"{index}. {dossier.title}\n"
        f"   Agency: {dossier.agency}\n"
        f"   AI Estimated Match: {dossier.checklist.winning_probability}%\n"
        f"   Estimated MOF Code(s): {_format_estimated_codes(dossier)}\n"
        f"   Estimated Capabilities: {_format_estimated_capabilities(dossier)}\n"
        f"   Closing Date: {dossier.closing_date or 'Not stated'}\n"
        f"   Recommended Action: {dossier.recommended_action or 'Not available - review manually.'}"
    )


def _build_manual_review_section(manual_review_dossiers: list[ManualReviewDossier]) -> list[str]:
    """Ranks every manual-review tender by the existing AI scoring engine
    (Phase 6's opportunity_score, carried onto each dossier as
    checklist.winning_probability) and shows only the top 5 in full detail -
    matched tenders aren't the only thing worth a human's attention, but a
    daily Telegram message showing all 20 manual-review tenders in full
    would be spam. Anything beyond the top 5 gets one summary line pointing
    at the full Executive Report instead.
    """
    total = len(manual_review_dossiers)
    lines = [f"Manual Review Summary: {total} tender(s) need manual review today."]

    if total == 0:
        lines.append("")
        return lines

    ranked = sorted(
        manual_review_dossiers, key=lambda d: d.checklist.winning_probability, reverse=True
    )
    top = ranked[:TOP_MANUAL_REVIEW_LIMIT]

    lines.append("")
    lines.append(f"Top {len(top)} Manual Review tender(s) (ranked by AI score):")
    lines.append("")
    for i, dossier in enumerate(top, start=1):
        lines.append(_format_manual_review_item(i, dossier))
        lines.append("")

    remaining = total - len(top)
    if remaining > 0:
        lines.append(f"...and {remaining} more Manual Review tenders.")
        lines.append("")
        lines.append("See today's Executive Report for the full list.")
        lines.append("")

    return lines


def build_summary_message(
    report_date: date,
    total_scanned: int,
    matched_count: int,
    high_priority_count: int,
    manual_review_dossiers: list[ManualReviewDossier],
    top_scores: list[OpportunityScore],
    report_path: Path,
) -> str:
    lines = [
        f"FAIS Daily Tender Report - {report_date.strftime('%d %B %Y')}",
        "",
        f"Tenders scanned: {total_scanned}",
        f"Matched tenders: {matched_count}",
        f"High priority opportunities: {high_priority_count}",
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

    lines.extend(_build_manual_review_section(manual_review_dossiers))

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
