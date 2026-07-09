"""Builds the short Telegram summary message for a daily report.

Plain text only (no Markdown/HTML parse_mode) - tender titles come from
government portals and can contain characters ("*", "_", "[") that would
otherwise need escaping to avoid Telegram rejecting the message.
"""

from datetime import date
from pathlib import Path

from ..manual_review.models import ManualReviewDossier
from ..manual_review.uploads import sanitize_agency_folder_name
from ..scorer.models import OpportunityScore

TOP_OPPORTUNITIES_LIMIT = 3
TOP_MANUAL_REVIEW_LIMIT = 5

# A Manual Review tender is "high-scoring" enough to warrant its own
# immediate alert (rather than just appearing in the daily digest) at the
# same threshold Phase 6/7 already use for "high priority" - one consistent
# meaning for that tier across the whole system.
MANUAL_REVIEW_ALERT_MIN_SCORE = 65

# Human-readable source names for the alert message ("Website: ePerolehan")
# - short display forms, distinct from config/tender_sources.yaml's longer
# "name" field (e.g. "ePerolehan Tender Notice") which is meant for reports.
SOURCE_DISPLAY_NAMES = {
    "eperolehan": "ePerolehan",
    "myprocurement": "MyProcurement",
}

# What's actually known to be publicly viewable without a supplier login,
# vs what Phase 4's investigation established neither ePerolehan nor
# MyProcurement ever exposes without one - real, structural facts about
# both portals (see downloader/service.py's _process_eperolehan /
# _process_myprocurement), not a per-tender guess. "Notice" is always
# public since a dossier only exists once we've already scraped its
# listing (title/agency/dates) from a public page.
PUBLIC_DOCUMENTS_CHECKLIST = [
    "✓ Notice",
    "✗ RFQ (Login Required)",
    "✗ BOQ (Login Required)",
]

# What the alert tells the user to go log in and fetch manually.
MANUAL_REVIEW_RECOMMENDED_DOCUMENTS = [
    "RFQ",
    "BOQ",
    "Specification",
]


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


def build_manual_review_alert_message(dossier: ManualReviewDossier) -> str:
    """A single immediate alert for one high-scoring Manual Review tender -
    separate from the daily digest's Top-5 summary, so a strong opportunity
    doesn't wait for tomorrow's digest to get the user's attention. Shows
    what's actually publicly viewable vs what needs a supplier login, then
    tells them exactly what to go download and where to put it so the
    uploads/ auto-ingestion pipeline (manual_review/uploads.py) can pick it
    up automatically.
    """
    source_name = SOURCE_DISPLAY_NAMES.get(dossier.source_id, dossier.source_id)
    folder_name = sanitize_agency_folder_name(dossier.agency)

    lines = [
        "\U0001f3af FAIS Tender Intelligence",
        "",
        "Agency:",
        dossier.agency,
        "",
        "Website:",
        source_name,
        "",
        "Tender:",
        dossier.title,
        "",
        "AI Match:",
        f"{dossier.checklist.winning_probability}%",
        "",
        "Status:",
        "⚠ Manual Download Required",
        "",
        "Public Documents:",
    ]
    lines.extend(PUBLIC_DOCUMENTS_CHECKLIST)
    lines += [
        "",
        "AI Recommendation:",
        "Please log in and download:",
    ]
    lines.extend(
        f"{i}. {doc}" for i, doc in enumerate(MANUAL_REVIEW_RECOMMENDED_DOCUMENTS, start=1)
    )
    lines += [
        "",
        "After downloading, place the files into:",
        f"uploads/{folder_name}/",
        "",
        "AI will automatically:",
        "✔ Read all documents",
        "✔ Extract requirements",
        "✔ Check MOF",
        "✔ Check CIDB / ISO",
        "✔ Generate proposal checklist",
        "✔ Estimate winning probability",
    ]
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
