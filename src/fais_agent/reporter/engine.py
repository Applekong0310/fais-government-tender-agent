"""Renders the executive daily tender intelligence report as Markdown.

Pure text-rendering logic only - no network access or file I/O here (that
lives in service.py). Written for a business owner, not a programmer: plain
language, no jargon, every number explained in context.
"""

from datetime import date

from ..downloader.models import DownloadRecord
from ..scorer.models import OpportunityScore

# Priority tiers reuse Phase 6's own star-rating thresholds (4-5 stars = 65+,
# 3 stars = 45-64, 1-2 stars = below 45) so "high/medium/low" here always
# means the same thing as the star rating shown next to it.
HIGH_PRIORITY_MIN_SCORE = 65
MEDIUM_PRIORITY_MIN_SCORE = 45
CLOSING_SOON_MAX_DAYS = 7


def _tier(score: OpportunityScore) -> str:
    if score.opportunity_score >= HIGH_PRIORITY_MIN_SCORE:
        return "high"
    if score.opportunity_score >= MEDIUM_PRIORITY_MIN_SCORE:
        return "medium"
    return "low"


def _format_date(value: date) -> str:
    return value.strftime("%d %B %Y")


def _format_matched_codes(score: OpportunityScore) -> str:
    if not score.matched_mof_codes:
        return "N/A (matched by keyword relevance only)"
    if len(score.matched_mof_codes) == 1:
        code = score.matched_mof_codes[0]
        description = score.matched_mof_description or ""
        return f"{code} ({description})" if description else code
    codes_text = ", ".join(score.matched_mof_codes)
    return f"{codes_text} (primary: {score.matched_mof_code} - {score.matched_mof_description})"


def _format_closing(score: OpportunityScore) -> str:
    if not score.closing_date:
        return "Unknown"
    if score.days_remaining is None:
        return score.closing_date
    if score.days_remaining < 0:
        return f"{score.closing_date} (already closed)"
    if score.days_remaining == 0:
        return f"{score.closing_date} (closes today)"
    return f"{score.closing_date} ({score.days_remaining} day(s) remaining)"


def _render_top_opportunity(index: int, score: OpportunityScore) -> str:
    lines = [f"### {index}. {score.title}", ""]
    lines.append(f"- **Government Agency:** {score.agency}")
    lines.append(f"- **Closing Date:** {_format_closing(score)}")
    lines.append(f"- **Opportunity Score:** {score.opportunity_score}/100")
    lines.append(f"- **Star Rating:** {score.star_rating}")
    lines.append(f"- **Matching MOF Code(s):** {_format_matched_codes(score)}")
    lines.append(f"- **Why it matched:** {score.match_reason}")
    lines.append(f"- **Risk Level:** {score.risk_level.capitalize()}")
    lines.append(f"- **Recommended Action:** {score.recommended_action}")
    if score.detail_url:
        lines.append(f"- **Link:** {score.detail_url}")
    lines.append("")
    return "\n".join(lines)


def _render_compact_table(scores: list[OpportunityScore]) -> str:
    if not scores:
        return "_None._\n"

    header = "| Title | Agency | Score | Stars | Closing Date | Risk |\n"
    header += "| --- | --- | --- | --- | --- | --- |\n"
    rows = []
    for score in scores:
        rows.append(
            f"| {score.title} | {score.agency} | {score.opportunity_score}/100 "
            f"| {score.star_rating} | {_format_closing(score)} | {score.risk_level.capitalize()} |"
        )
    return header + "\n".join(rows) + "\n"


def _render_closing_soon(scores: list[OpportunityScore]) -> str:
    closing_soon = [
        score
        for score in scores
        if score.days_remaining is not None and 0 <= score.days_remaining <= CLOSING_SOON_MAX_DAYS
    ]
    closing_soon.sort(key=lambda score: score.days_remaining)

    if not closing_soon:
        return f"_No opportunities are closing within {CLOSING_SOON_MAX_DAYS} days._\n"

    header = "| Title | Agency | Days Remaining | Star Rating | Recommended Action |\n"
    header += "| --- | --- | --- | --- | --- |\n"
    rows = [
        f"| {score.title} | {score.agency} | {score.days_remaining} "
        f"| {score.star_rating} | {score.recommended_action} |"
        for score in closing_soon
    ]
    return header + "\n".join(rows) + "\n"


def _render_manual_review(records: list[DownloadRecord]) -> str:
    if not records:
        return "_No tenders require manual review right now._\n"

    header = "| Title | Where to check | Reason |\n"
    header += "| --- | --- | --- |\n"
    rows = [
        f"| {record.title} | {record.detail_url or 'N/A'} | {record.error_message or ''} |"
        for record in records
    ]
    return header + "\n".join(rows) + "\n"


def _build_ai_recommendations(
    scores: list[OpportunityScore], manual_review_records: list[DownloadRecord]
) -> str:
    if not scores:
        return (
            "No matching tenders were found today. No immediate action is required - "
            "continue normal daily monitoring."
        )

    high_priority = [s for s in scores if _tier(s) == "high"]
    low_priority = [s for s in scores if _tier(s) == "low"]
    urgent = [
        s for s in scores if s.days_remaining is not None and 0 <= s.days_remaining <= CLOSING_SOON_MAX_DAYS
    ]

    lines = []

    if high_priority:
        top = high_priority[0]
        focus = (
            f"Focus today on **{top.title}** ({top.agency}), our top-ranked opportunity at "
            f"{top.opportunity_score}/100 ({top.star_rating})."
        )
    else:
        top = scores[0]
        focus = (
            f"No high-priority opportunities were found today. The best available option is "
            f"**{top.title}** ({top.agency}) at {top.opportunity_score}/100 ({top.star_rating}), "
            f"worth only a quick review."
        )
    lines.append(f"**What should FAIS focus on today?** {focus}")

    if urgent:
        submit_first = min(urgent, key=lambda s: (s.days_remaining, -s.opportunity_score))
        lines.append(
            "**Which tender should be submitted first?** "
            f"**{submit_first.title}** ({submit_first.agency}) - closing in "
            f"{submit_first.days_remaining} day(s) on {submit_first.closing_date}, "
            f"scored {submit_first.opportunity_score}/100 ({submit_first.star_rating})."
        )
    elif high_priority:
        top = high_priority[0]
        lines.append(
            "**Which tender should be submitted first?** "
            f"**{top.title}** ({top.agency}) - our highest-scoring opportunity, "
            f"closing {top.closing_date or 'date unknown'}."
        )
    else:
        lines.append(
            "**Which tender should be submitted first?** "
            "None of today's opportunities are strong enough to prioritize a submission."
        )

    if low_priority:
        names = "; ".join(f"{s.title} ({s.agency})" for s in low_priority[:5])
        more = f", and {len(low_priority) - 5} more" if len(low_priority) > 5 else ""
        lines.append(
            "**Which opportunities can be ignored?** "
            f"Low-relevance tenders can be deprioritized: {names}{more}."
        )
    else:
        lines.append(
            "**Which opportunities can be ignored?** None flagged as low-relevance today."
        )

    action_parts = []
    if urgent:
        action_parts.append(
            f"{len(urgent)} tender(s) close within {CLOSING_SOON_MAX_DAYS} days and need "
            f"prompt bid-preparation decisions"
        )
    if manual_review_records:
        action_parts.append(
            f"{len(manual_review_records)} tender document(s) require manual review on the "
            f"source website since they could not be downloaded automatically"
        )
    if not action_parts:
        action_parts.append(
            "there are no urgent deadlines or manual-review items today - routine monitoring is sufficient"
        )
    management_action = "; ".join(action_parts)
    management_action = management_action[0].upper() + management_action[1:] + "."
    lines.append(f"**What action should management take today?** {management_action}")

    return "\n\n".join(lines)


def render_report(
    report_date: date,
    total_scanned: int,
    scores: list[OpportunityScore],
    manual_review_records: list[DownloadRecord],
) -> str:
    high = [s for s in scores if _tier(s) == "high"]
    medium = [s for s in scores if _tier(s) == "medium"]
    low = [s for s in scores if _tier(s) == "low"]

    sections = []

    sections.append("**FAIS Government Intelligence Platform - Executive Daily Tender Report**\n")

    sections.append("# Executive Summary\n")
    sections.append(
        f"- **Date:** {_format_date(report_date)}\n"
        f"- **Total tenders scanned:** {total_scanned}\n"
        f"- **Total matched:** {len(scores)}\n"
        f"- **Total high-priority opportunities:** {len(high)}\n"
        f"- **Total manual review items:** {len(manual_review_records)}\n"
    )

    sections.append("# Top Opportunities\n")
    if high:
        sections.append(
            "\n".join(_render_top_opportunity(i, s) for i, s in enumerate(high, start=1))
        )
    else:
        sections.append("_No high-priority opportunities today._\n")

    sections.append("# Medium Opportunities\n")
    sections.append(_render_compact_table(medium))

    sections.append("# Low Opportunities\n")
    sections.append(_render_compact_table(low))

    sections.append("# Closing Soon\n")
    sections.append(_render_closing_soon(scores))

    sections.append("# Manual Review Required\n")
    sections.append(_render_manual_review(manual_review_records))

    sections.append("# AI Recommendations\n")
    sections.append(_build_ai_recommendations(scores, manual_review_records))

    return "\n".join(sections) + "\n"
