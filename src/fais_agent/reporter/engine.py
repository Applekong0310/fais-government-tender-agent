"""Renders the executive daily tender intelligence report as Markdown.

Pure text-rendering logic only - no network access or file I/O here (that
lives in service.py). Written for a business owner, not a programmer: plain
language, no jargon, every number explained in context.
"""

from datetime import date

from ..manual_review.models import ManualReviewDossier
from ..matcher.relevance import TIER_LABELS
from ..scorer.models import OpportunityScore

# Priority tiers reuse the scorer's own tier thresholds (Must Bid/Highly
# Recommended = 70+, Worth Reviewing = 50-69, Low Priority/Ignore = below
# 50) so "high/medium/low" here always means the same thing as the star
# rating and tier_label shown next to it.
HIGH_PRIORITY_MIN_SCORE = 70
MEDIUM_PRIORITY_MIN_SCORE = 50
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
    lines.append(f"- **Website:** {score.source_id}")
    lines.append(f"- **Closing Date:** {_format_closing(score)}")
    lines.append(f"- **Estimated Value:** {score.estimated_value or 'Not stated'}")
    lines.append(
        f"- **Winning Probability:** {score.opportunity_score}% "
        f"({score.star_rating} {score.tier_label})"
    )
    lines.append(f"- **Matching MOF Code(s):** {_format_matched_codes(score)}")
    lines.append(f"- **Why it matched:** {score.match_reason}")
    lines.append(f"- **Positive Reasons:** {' '.join(score.positive_reasons)}")
    lines.append(f"- **Negative Risks:** {' '.join(score.negative_risks)}")
    lines.append(f"- **Competitors likely to bid:** {score.competitors_note}")
    lines.append(f"- **Risk Level:** {score.risk_level.capitalize()}")
    lines.append(f"- **Recommended Action:** {score.recommended_action}")
    if score.detail_url:
        lines.append(f"- **Link:** {score.detail_url}")
    lines.append("")
    return "\n".join(lines)


def _render_compact_table(scores: list[OpportunityScore]) -> str:
    if not scores:
        return "_None._\n"

    header = "| Title | Agency | Score | Tier | Closing Date | Risk |\n"
    header += "| --- | --- | --- | --- | --- | --- |\n"
    rows = []
    for score in scores:
        rows.append(
            f"| {score.title} | {score.agency} | {score.opportunity_score}/100 "
            f"| {score.star_rating} {score.tier_label} | {_format_closing(score)} "
            f"| {score.risk_level.capitalize()} |"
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


def _format_predicted_codes(dossier: ManualReviewDossier) -> str:
    if not dossier.predicted_mof_codes:
        return "None identified from the title/agency text alone."
    parts = []
    for prediction in dossier.predicted_mof_codes:
        hits = ", ".join(prediction.keyword_hits)
        parts.append(f"{prediction.code} ({prediction.description}) - matched on: {hits}")
    return "; ".join(parts)


def _format_predicted_capabilities(dossier: ManualReviewDossier) -> str:
    if not dossier.predicted_capabilities:
        return "None identified from the title/agency text alone."
    return ", ".join(dossier.predicted_capabilities)


def _format_checklist_yes_no(checklist) -> str:
    items = [
        ("CIDB", checklist.needs_cidb),
        ("ISO", checklist.needs_iso),
        ("Presentation", checklist.needs_presentation),
        ("Company Profile", checklist.needs_company_profile),
        ("Bank Guarantee", checklist.needs_bank_guarantee),
        ("Past Experience", checklist.needs_past_experience),
        ("Technical Proposal", checklist.needs_technical_proposal),
    ]
    return " | ".join(f"{label}: {'Yes' if needed else 'No'}" for label, needed in items)


def _format_readiness(readiness) -> str:
    items = [
        ("CIDB", readiness.cidb_ready),
        ("ISO", readiness.iso_ready),
        ("Bank Guarantee", readiness.bank_guarantee_ready),
        ("Past Experience", readiness.past_experience_ready),
        ("Company Profile", readiness.company_profile_ready),
    ]
    return " | ".join(f"{label}: {'Ready' if ready else 'Missing'}" for label, ready in items)


def _render_manual_review(dossiers: list[ManualReviewDossier]) -> str:
    if not dossiers:
        return "_No tenders require manual review right now._\n"

    blocks = []
    for i, dossier in enumerate(dossiers, start=1):
        checklist = dossier.checklist
        readiness = dossier.readiness
        lines = [f"### {i}. {dossier.title}", ""]
        lines.append(f"- **Government Agency:** {dossier.agency}")
        lines.append(f"- **Why it is still worth reviewing:** {dossier.why_manual_review}")
        lines.append(f"- **Predicted MOF code(s):** {_format_predicted_codes(dossier)}")
        lines.append(f"- **Predicted required capabilities:** {_format_predicted_capabilities(dossier)}")
        lines.append(f"- **Estimated confidence:** {dossier.predicted_match_probability}%")
        if dossier.relevance is not None:
            relevance = dossier.relevance
            tier_label = TIER_LABELS.get(relevance.tier, relevance.tier)
            lines.append(f"- **Relevance:** {tier_label} - {relevance.reason}")
            if relevance.matched_positive_keywords:
                lines.append(
                    f"- **Matched positive keywords:** {', '.join(relevance.matched_positive_keywords)}"
                )
            if relevance.detected_negative_keywords:
                lines.append(
                    f"- **Detected negative keywords:** {', '.join(relevance.detected_negative_keywords)}"
                )
        lines.append(f"- **Budget:** {checklist.budget or 'Not stated - check the real document.'}")
        lines.append(f"- **Requirements checklist:** {_format_checklist_yes_no(checklist)}")
        lines.append(f"- **Winning Probability:** {checklist.winning_probability}%")
        lines.append(f"- **Checklist notes:** {checklist.summary}")
        lines.append(
            f"- **Readiness (knowledge/ documents on file):** "
            f"{'Ready' if readiness.overall_ready else 'Missing document(s)'} "
            f"({readiness.readiness_percentage}%) - {_format_readiness(readiness)}"
        )
        if readiness.gaps:
            lines.append(f"- **Gaps:** {' '.join(readiness.gaps)}")
        if readiness.reminders:
            lines.append(f"- **Reminders:** {' '.join(readiness.reminders)}")
        lines.append(f"- **What to manually download:** {dossier.download_instructions}")
        lines.append(
            "- **After you upload the PDF:** run "
            f"`analyze_uploaded_pdf(path, tender_ref=\"{dossier.tender_ref}\")` to automatically "
            "re-read the real document text and refine this checklist."
        )
        if dossier.detail_url:
            lines.append(f"- **Link:** {dossier.detail_url}")
        lines.append("")
        blocks.append("\n".join(lines))

    return "\n".join(blocks)


def _build_ai_recommendations(
    scores: list[OpportunityScore], manual_review_dossiers: list[ManualReviewDossier]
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
    if manual_review_dossiers:
        action_parts.append(
            f"{len(manual_review_dossiers)} tender document(s) require manual review on the "
            f"source website since they could not be downloaded automatically"
        )
    if not action_parts:
        action_parts.append(
            "there are no urgent deadlines or manual-review items today - routine monitoring is sufficient"
        )
    management_action = "; ".join(action_parts)
    management_action = management_action[0].upper() + management_action[1:] + "."
    lines.append(f"**What action should management take today?** {management_action}")

    if high_priority:
        top = high_priority[0]
        biggest = (
            f"**{top.title}** ({top.agency}) - {top.opportunity_score}/100 ({top.star_rating}), "
            f"{top.match_reason}"
        )
    else:
        biggest = "None of today's opportunities stand out - keep monitoring for stronger matches."
    lines.append(f"**What is today's biggest opportunity?** {biggest}")

    return "\n\n".join(lines)


def _build_executive_verdict(
    scores: list[OpportunityScore], manual_review_dossiers: list[ManualReviewDossier]
) -> str:
    """The Head of Government Business Development's decisive call for the
    day - a YES/NO bid decision on the single best opportunity found, not
    a soft "worth reviewing" hedge. Separate from "AI Recommendations"
    above (which is tactical/operational); this is the strategic go/no-go
    verdict per the explicit brief this answers to: "Never optimise for
    finding many tenders. Optimise for helping FAIS WIN MORE TENDERS."
    """
    top = scores[0] if scores else None

    if top is not None:
        would_bid = top.opportunity_score >= HIGH_PRIORITY_MIN_SCORE
        lines = [f"1. **Would I bid?** {'YES' if would_bid else 'NO'}"]
        why = f"{top.title} ({top.agency}) scores {top.opportunity_score}% ({top.tier_label})."
        if top.positive_reasons:
            why += " " + " ".join(top.positive_reasons)
        lines.append(f"2. **Why?** {why}")
        value_line = (
            f"Tender value {top.estimated_value} stated - assess margin against our standard "
            "event-management rates before committing."
            if top.estimated_value
            else "Value not stated in the listing - estimate from scope before committing resources."
        )
        lines.append(f"3. **Expected profit opportunity:** {value_line}")
        difficulty = f"{top.risk_level.capitalize()} risk."
        if top.negative_risks:
            difficulty += " " + " ".join(top.negative_risks)
        lines.append(f"4. **Expected difficulty:** {difficulty}")
        lines.append(f"5. **Strategic recommendation:** {top.recommended_action}")
        return "\n\n".join(lines)

    if manual_review_dossiers:
        best_manual = max(manual_review_dossiers, key=lambda d: d.checklist.winning_probability)
        would_bid = best_manual.checklist.winning_probability >= HIGH_PRIORITY_MIN_SCORE
        lines = [f"1. **Would I bid?** {'YES' if would_bid else 'NO - not yet'}"]
        lines.append(
            f"2. **Why?** {best_manual.title} ({best_manual.agency}) is our best Manual Review "
            f"lead at {best_manual.checklist.winning_probability}% estimated match, but its real "
            "document hasn't been reviewed yet - download and confirm scope first."
        )
        lines.append(
            "3. **Expected profit opportunity:** Cannot be assessed until the real tender "
            "document is reviewed."
        )
        lines.append("4. **Expected difficulty:** Unknown until manual review is complete.")
        lines.append(
            "5. **Strategic recommendation:** "
            f"{best_manual.recommended_action or 'Download and review the real document before deciding.'}"
        )
        return "\n\n".join(lines)

    return "\n\n".join(
        [
            "1. **Would I bid?** NO",
            "2. **Why?** No relevant opportunities were found today.",
            "3. **Expected profit opportunity:** None today.",
            "4. **Expected difficulty:** N/A.",
            "5. **Strategic recommendation:** Continue routine daily monitoring - no action needed today.",
        ]
    )


def render_report(
    report_date: date,
    total_scanned: int,
    scores: list[OpportunityScore],
    manual_review_dossiers: list[ManualReviewDossier],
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
        f"- **Total manual review items:** {len(manual_review_dossiers)}\n"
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
    sections.append(
        "_Manual Review AI: for every tender that could not be downloaded automatically, "
        "an estimate of relevance, likely MOF codes/capabilities, and exact download "
        "instructions - built from title/agency text alone until you upload the real PDF._\n"
    )
    sections.append(_render_manual_review(manual_review_dossiers))

    sections.append("# AI Recommendations\n")
    sections.append(_build_ai_recommendations(scores, manual_review_dossiers))

    sections.append("# Executive Verdict\n")
    sections.append(_build_executive_verdict(scores, manual_review_dossiers))

    return "\n".join(sections) + "\n"
