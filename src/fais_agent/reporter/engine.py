"""Renders the executive daily tender intelligence report as Markdown.

Pure text-rendering logic only - no network access or file I/O here (that
lives in service.py). Written for a business owner, not a programmer: plain
language, no jargon, every number explained in context.
"""

from datetime import date

from ..manual_review.models import ManualReviewDossier
from ..matcher.relevance import TIER_LABELS
from ..scorer.models import OpportunityScore
from .verdict import BusinessVerdict, build_business_verdict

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
    lines.append(f"- **Score Breakdown:** {score.score_reason}")
    lines.append(f"- **Matching MOF Code(s):** {_format_matched_codes(score)}")
    lines.append(f"- **Why it matched:** {score.match_reason}")
    lines.append(f"- **Positive Reasons:** {' '.join(score.positive_reasons)}")
    lines.append(f"- **Negative Risks:** {' '.join(score.negative_risks)}")
    lines.append(f"- **Competitors likely to bid:** {score.competitors_note}")
    lines.append(f"- **Agency Intelligence:** {score.agency_intelligence_note}")
    lines.append(f"- **Similar Historical Tenders:** {score.historical_pattern_note}")
    lines.append(f"- **Profitability Estimate:** {score.profitability_note}")
    lines.append(
        f"- **Proposal Readiness:** "
        f"{'Ready' if score.readiness.overall_ready else 'Gap(s) present'} "
        f"({score.readiness.readiness_percentage}%)"
    )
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


def _build_executive_summary(
    scores: list[OpportunityScore], manual_review_dossiers: list[ManualReviewDossier]
) -> str:
    """Answers the four fixed questions a Managing Director needs to read
    this report in under two minutes: what to bid, what to ignore, what to
    prepare, and today's single biggest opportunity. Generated from the
    actual numbers in the report, not a canned template.
    """
    if not scores:
        if manual_review_dossiers:
            return (
                f"No matched tenders scored today, but {len(manual_review_dossiers)} tender(s) "
                "need manual document review - see the Manual Review Required section below."
            )
        return (
            "No matching tenders were found today. No immediate action is required - "
            "continue normal daily monitoring."
        )

    high_priority = [s for s in scores if _tier(s) == "high"]
    low_priority = [s for s in scores if _tier(s) == "low"]
    urgent = [
        s for s in scores if s.days_remaining is not None and 0 <= s.days_remaining <= CLOSING_SOON_MAX_DAYS
    ]
    needs_prep = [s for s in high_priority if not s.readiness.overall_ready]

    lines = []

    if high_priority:
        top = high_priority[0]
        bid_today = (
            f"**{top.title}** ({top.agency}) - {top.opportunity_score}/100 "
            f"({top.star_rating} {top.tier_label}). {top.recommended_action}"
        )
        if len(high_priority) > 1:
            others = "; ".join(f"{s.title} ({s.agency})" for s in high_priority[1:4])
            more = f", and {len(high_priority) - 4} more" if len(high_priority) > 4 else ""
            bid_today += f" Also worth preparing: {others}{more}."
    else:
        bid_today = "No high-priority opportunities today - nothing worth bidding on right now."
    lines.append(f"**What should we bid today?** {bid_today}")

    if low_priority:
        names = "; ".join(f"{s.title} ({s.agency})" for s in low_priority[:5])
        more = f", and {len(low_priority) - 5} more" if len(low_priority) > 5 else ""
        ignore = f"{names}{more} - low win probability or poor fit for our scope."
    else:
        ignore = "Nothing flagged as low-priority today."
    lines.append(f"**What should we ignore?** {ignore}")

    prepare_parts = []
    if urgent:
        prepare_parts.append(
            f"{len(urgent)} tender(s) close within {CLOSING_SOON_MAX_DAYS} days and need "
            f"prompt bid-preparation decisions"
        )
    if needs_prep:
        names = "; ".join(
            f"{s.title} ({'; '.join(s.readiness.gaps) if s.readiness.gaps else 'preparation needed'})"
            for s in needs_prep[:3]
        )
        prepare_parts.append(
            f"{len(needs_prep)} high-priority tender(s) still have a proposal-readiness gap: {names}"
        )
    if manual_review_dossiers:
        prepare_parts.append(
            f"{len(manual_review_dossiers)} tender document(s) require manual review on the "
            f"source website since they could not be downloaded automatically"
        )
    if prepare_parts:
        prepare = "; ".join(prepare_parts) + "."
        prepare = prepare[0].upper() + prepare[1:]
    else:
        prepare = "Nothing urgent - no upcoming deadlines, readiness gaps, or manual-review items today."
    lines.append(f"**What should we prepare?** {prepare}")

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


def _render_business_verdict(verdict: BusinessVerdict) -> str:
    """The Head of Government Business Development's decisive call for the
    day - a YES/NO/MAYBE bid decision on the single best opportunity
    found, not a soft "worth reviewing" hedge. Separate from the Executive
    Summary above (which is tactical/operational); this is the strategic
    go/no-go verdict per the explicit brief this answers to: "Never
    optimise for finding many tenders. Optimise for helping FAIS WIN MORE
    TENDERS."
    """
    return "\n\n".join(
        [
            f"1. **Would I bid?** {verdict.decision}",
            f"2. **Why?** {verdict.why}",
            f"3. **Commercial opportunity:** {verdict.commercial_opportunity}",
            f"4. **Commercial risk:** {verdict.commercial_risk}",
            f"5. **Operational risk:** {verdict.operational_risk}",
            f"6. **Preparation effort:** {verdict.preparation_effort}",
            f"7. **Estimated ROI:** {verdict.estimated_roi}",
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

    # Verdict + action summary come right after the headline counts (not
    # buried after the detailed tables below) so a Managing Director can
    # read the decisive call and today's four key questions in well under
    # two minutes without scrolling through Top/Medium/Low Opportunities.
    sections.append("# Executive Verdict\n")
    sections.append(_render_business_verdict(build_business_verdict(scores, manual_review_dossiers)))
    sections.append("")

    sections.append("# What To Do Today\n")
    sections.append(_build_executive_summary(scores, manual_review_dossiers))
    sections.append("")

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

    return "\n".join(sections) + "\n"
