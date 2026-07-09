"""Builds the daily Telegram report message and the per-tender Manual
Review alert message.

Plain text only (no Markdown/HTML parse_mode) - tender titles come from
government portals and can contain characters ("*", "_", "[") that would
otherwise need escaping to avoid Telegram rejecting the message.
"""

from datetime import date, datetime

from ..awards.models import AwardResult
from ..manual_review.models import ManualReviewDossier, TenderReadiness
from ..manual_review.uploads import sanitize_agency_folder_name
from ..matcher.relevance import TIER_LABELS
from ..scorer.models import OpportunityScore

TOP_OPPORTUNITIES_LIMIT = 5
TOP_AWARDS_LIMIT = 5

# Every Manual Review tender is included in the digest - never capped or
# summarized as "...and X more" - split across multiple Telegram messages
# in batches of this size instead: message 1 carries Summary + Top 5
# Opportunities + Manual Review 1-5, then each subsequent message carries
# the next batch (6-10, 11-15, ...), with anything beyond 15 folded into
# one final "remaining" message alongside Award Intelligence/Proposal
# Readiness/AI Advice.
MANUAL_REVIEW_BATCH_SIZE = 5

# A tender is "high priority" - warranting its own Manual Review alert, and
# a Proposal Readiness breakdown in the digest - at the scorer's own
# "Highly Recommended" tier floor (70), so this one number always means
# the same thing across the whole system.
HIGH_PRIORITY_MIN_SCORE = 70
MANUAL_REVIEW_ALERT_MIN_SCORE = HIGH_PRIORITY_MIN_SCORE

# Human-readable source names ("Source: ePerolehan") - short display forms,
# distinct from config/tender_sources.yaml's longer "name" field (e.g.
# "ePerolehan Tender Notice") which is meant for the Markdown report.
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

# What the per-tender alert tells the user to go log in and fetch manually.
MANUAL_REVIEW_RECOMMENDED_DOCUMENTS = [
    "RFQ",
    "BOQ",
    "Specification",
]

# checklist field -> short display label, for "Documents Likely Required"
# and the Proposal Readiness Ready/Missing lists.
_CHECKLIST_DOCUMENT_LABELS = [
    ("needs_cidb", "CIDB"),
    ("needs_iso", "ISO"),
    ("needs_presentation", "Presentation"),
    ("needs_company_profile", "Company Profile"),
    ("needs_bank_guarantee", "Bank Guarantee"),
    ("needs_past_experience", "Past Experience"),
    ("needs_technical_proposal", "Technical Proposal"),
]

_READINESS_ITEM_LABELS = [
    ("cidb_ready", "CIDB"),
    ("iso_ready", "ISO"),
    ("bank_guarantee_ready", "Bank Guarantee"),
    ("past_experience_ready", "Past Experience"),
    ("company_profile_ready", "Company Profile"),
]


def _source_name(source_id: str) -> str:
    return SOURCE_DISPLAY_NAMES.get(source_id, source_id)


def _format_documents_likely_required(dossier: ManualReviewDossier) -> str:
    labels = [label for field, label in _CHECKLIST_DOCUMENT_LABELS if getattr(dossier.checklist, field)]
    return ", ".join(labels) if labels else "None detected - confirm manually against the real document."


def _format_estimated_codes(dossier: ManualReviewDossier) -> str:
    if not dossier.predicted_mof_codes:
        return "None identified"
    return ", ".join(f"{p.code} ({p.description})" for p in dossier.predicted_mof_codes)


def _format_estimated_capabilities(dossier: ManualReviewDossier) -> str:
    if not dossier.predicted_capabilities:
        return "None identified"
    return ", ".join(dossier.predicted_capabilities)


def _format_relevance_line(dossier: ManualReviewDossier) -> str | None:
    relevance = dossier.relevance
    if relevance is None:
        return None
    tier_label = TIER_LABELS.get(relevance.tier, relevance.tier)
    line = f"   Why Included: {tier_label}"
    if relevance.matched_positive_keywords:
        line += f" | Matched Keywords: {', '.join(relevance.matched_positive_keywords)}"
    if relevance.detected_negative_keywords:
        line += f" | Note: {', '.join(relevance.detected_negative_keywords)}"
    return line


def _format_manual_review_item(index: int, dossier: ManualReviewDossier) -> str:
    lines = [
        f"{index}. {dossier.title}",
        f"   Agency: {dossier.agency}",
        f"   Source: {_source_name(dossier.source_id)}",
        f"   Estimated Match: {dossier.checklist.winning_probability}%",
        f"   Estimated MOF: {_format_estimated_codes(dossier)}",
        f"   Estimated Capabilities: {_format_estimated_capabilities(dossier)}",
        f"   Closing Date: {dossier.closing_date or 'Not stated'}",
        f"   Documents Likely Required: {_format_documents_likely_required(dossier)}",
    ]
    relevance_line = _format_relevance_line(dossier)
    if relevance_line:
        lines.append(relevance_line)
    lines.append(
        f"   Recommended Action: {dossier.recommended_action or 'Not available - review manually.'}"
    )
    return "\n".join(lines)


def _rank_manual_review(manual_review_dossiers: list[ManualReviewDossier]) -> list[ManualReviewDossier]:
    """Ranks every manual-review tender by the existing AI scoring engine
    (Phase 6's opportunity_score, carried onto each dossier as
    checklist.winning_probability) - every tender appears somewhere in the
    digest, just split across multiple messages once there are more than
    MANUAL_REVIEW_BATCH_SIZE of them (see build_daily_digest_messages).
    """
    return sorted(manual_review_dossiers, key=lambda d: d.checklist.winning_probability, reverse=True)


def _build_manual_review_batch_block(
    batch: list[ManualReviewDossier], start_index: int, title: str
) -> str:
    if not batch:
        return f"{title}\n\nNo tenders need manual review today."

    lines = [title, ""]
    for offset, dossier in enumerate(batch):
        lines.append(_format_manual_review_item(start_index + offset, dossier))
        lines.append("")
    return "\n".join(lines).rstrip()


def _format_matching_mof(score: OpportunityScore) -> str:
    if not score.matched_mof_codes:
        return "N/A (keyword relevance only)"
    codes_text = ", ".join(score.matched_mof_codes)
    return f"{codes_text} ({score.matched_mof_description})" if score.matched_mof_description else codes_text


def _format_opportunity_item(index: int, score: OpportunityScore) -> str:
    return (
        f"{index}. {score.title}\n"
        f"   Agency: {score.agency}\n"
        f"   Source: {_source_name(score.source_id)}\n"
        f"   Closing Date: {score.closing_date or 'Not stated'}\n"
        f"   Estimated Value: {score.estimated_value or 'Not stated'}\n"
        f"   Winning Probability: {score.opportunity_score}% ({score.star_rating} {score.tier_label})\n"
        f"   Matching MOF: {_format_matching_mof(score)}\n"
        f"   Positive Reasons: {'; '.join(score.positive_reasons)}\n"
        f"   Negative Risks: {'; '.join(score.negative_risks)}\n"
        f"   Competitors: {score.competitors_note}\n"
        f"   Recommended Action: {score.recommended_action}"
    )


def _build_top_opportunities_section(top_scores: list[OpportunityScore]) -> list[str]:
    lines = ["⭐ Top 5 Opportunities", ""]
    top = top_scores[:TOP_OPPORTUNITIES_LIMIT]

    if not top:
        lines.append("No matched opportunities today.")
        lines.append("")
        return lines

    for i, score in enumerate(top, start=1):
        lines.append(_format_opportunity_item(i, score))
        lines.append("")

    return lines


def _build_award_intelligence_section(recent_awards: list[AwardResult]) -> list[str]:
    """Shows the most recent published award results, if any are on file.

    Always empty today - the Award Result Agent (Module 1: searching public
    sources for award result pages) hasn't been built yet, so
    data/awards/awards.json never exists yet. This section is wired up so
    it starts working automatically the day that module ships, without any
    further report/notifier changes.
    """
    lines = ["🏆 Recent Award Intelligence", ""]

    if not recent_awards:
        lines.append("No award data available yet.")
        lines.append("")
        return lines

    for award in recent_awards[:TOP_AWARDS_LIMIT]:
        lines.append(
            f"Winner: {award.winner_company}\n"
            f"Award Value: {award.award_amount or 'Not stated'}\n"
            f"Agency: {award.agency}"
        )
        lines.append("")

    return lines


def _build_proposal_readiness_section(
    top_scores: list[OpportunityScore], top_readiness: list[TenderReadiness]
) -> list[str]:
    """Shows Ready/Missing/Readiness % for each high-priority opportunity
    (score >= HIGH_PRIORITY_MIN_SCORE) among the Top 5 - readiness is
    estimated from title/agency text the same way a Manual Review dossier's
    is, computed by the caller (reporter/service.py) since it needs the
    real knowledge_base to do so.
    """
    lines = ["📋 Proposal Readiness", ""]

    high_priority_pairs = [
        (score, readiness)
        for score, readiness in zip(top_scores, top_readiness)
        if score.opportunity_score >= HIGH_PRIORITY_MIN_SCORE
    ]

    if not high_priority_pairs:
        lines.append("No high priority tenders today.")
        lines.append("")
        return lines

    for score, readiness in high_priority_pairs:
        ready_labels = [label for field, label in _READINESS_ITEM_LABELS if getattr(readiness, field)]
        missing_labels = [
            label for field, label in _READINESS_ITEM_LABELS if not getattr(readiness, field)
        ]
        lines.append(
            f"{score.title}\n"
            f"Ready: {', '.join(ready_labels) if ready_labels else 'None'}\n"
            f"Missing: {', '.join(missing_labels) if missing_labels else 'None'}\n"
            f"Readiness Percentage: {readiness.readiness_percentage}%"
        )
        lines.append("")

    return lines


def _build_ai_advice_section(
    top_scores: list[OpportunityScore],
    manual_review_dossiers: list[ManualReviewDossier],
    ignored_count: int,
) -> list[str]:
    """The Head of Government Business Development's decisive call for the
    day - evaluates the single best opportunity found (a scored/matched
    tender, or failing that the best Manual Review lead) with a YES/NO
    bid decision, not a soft "worth reviewing" hedge. Per the explicit
    brief this answers to: "Never optimise for finding many tenders.
    Optimise for helping FAIS WIN MORE TENDERS."
    """
    lines = ["🧠 AI Executive Advice", ""]

    top_score = top_scores[0] if top_scores else None

    if top_score is not None:
        would_bid = top_score.opportunity_score >= HIGH_PRIORITY_MIN_SCORE
        lines.append(f"Would I bid? {'YES' if would_bid else 'NO'}")
        why = f"{top_score.title} ({top_score.agency}) scores {top_score.opportunity_score}% ({top_score.tier_label})."
        if top_score.positive_reasons:
            why += f" {top_score.positive_reasons[0]}"
        lines.append(f"Why: {why}")
        if top_score.estimated_value:
            lines.append(
                f"Expected profit opportunity: tender value {top_score.estimated_value} stated - "
                "assess margin against our standard event-management rates before committing."
            )
        else:
            lines.append(
                "Expected profit opportunity: value not stated in the listing - estimate from "
                "scope before committing resources."
            )
        difficulty = f"{top_score.risk_level.capitalize()} risk."
        if top_score.negative_risks:
            difficulty += f" {top_score.negative_risks[0]}"
        lines.append(f"Expected difficulty: {difficulty}")
        lines.append(f"Strategic recommendation: {top_score.recommended_action}")
    elif manual_review_dossiers:
        best_manual = max(manual_review_dossiers, key=lambda d: d.checklist.winning_probability)
        would_bid = best_manual.checklist.winning_probability >= HIGH_PRIORITY_MIN_SCORE
        lines.append(f"Would I bid? {'YES' if would_bid else 'NO - not yet'}")
        lines.append(
            f"Why: {best_manual.title} ({best_manual.agency}) is our best Manual Review lead at "
            f"{best_manual.checklist.winning_probability}% estimated match, but its real document "
            "hasn't been reviewed yet - download and confirm scope first."
        )
        lines.append(
            "Expected profit opportunity: cannot be assessed until the real tender document is reviewed."
        )
        lines.append("Expected difficulty: unknown until manual review is complete.")
        lines.append(
            f"Strategic recommendation: {best_manual.recommended_action or 'Download and review the real document before deciding.'}"
        )
    else:
        lines.append("Would I bid? NO")
        lines.append("Why: no relevant opportunities were found today.")
        lines.append("Expected profit opportunity: none today.")
        lines.append("Expected difficulty: n/a.")
        lines.append("Strategic recommendation: continue routine daily monitoring - no action needed today.")

    if ignored_count:
        lines.append(
            f"({ignored_count} tender(s) today showed no relevance to our MOF codes or "
            "event-management scope - already excluded, not shown above.)"
        )

    return lines


def build_daily_digest_messages(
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
) -> list[str]:
    """Builds the daily digest as one or more Telegram messages.

    No local file path is included here - the full Executive Report is
    sent separately as a PDF (and Excel, if generated) document attachment
    by notifier/service.py, since a local Windows path
    ("C:\\Users\\...") is meaningless (and exposes local machine details)
    to anyone reading it in Telegram.

    Every Manual Review tender is included, never capped - see
    MANUAL_REVIEW_BATCH_SIZE's docstring for exactly how the batching
    works. Message count varies: 1 message if <=5 Manual Review tenders,
    up to 4 if there are more than 15.
    """
    ranked_manual_review = _rank_manual_review(manual_review_dossiers)
    total_manual_review = len(ranked_manual_review)

    date_block = f"📅 Date\n{report_date.strftime('%d %B %Y')}"
    summary_block = (
        "📊 Summary\n"
        f"- Total tenders scanned: {total_scanned}\n"
        f"- Total exact MOF matches: {exact_match_count}\n"
        f"- Total AI estimated matches: {ai_estimated_match_count}\n"
        f"- Total manual review: {total_manual_review}\n"
        f"- Total ignored: {ignored_count}"
    )
    top_opportunities_block = "\n".join(_build_top_opportunities_section(top_scores)).rstrip()

    batch_1 = ranked_manual_review[0:5]
    batch_2 = ranked_manual_review[5:10]
    batch_3 = ranked_manual_review[10:15]
    batch_4 = ranked_manual_review[15:]

    batch_1_title = "⭐ Manual Review" if total_manual_review <= 5 else "⭐ Manual Review 1-5"
    manual_review_block_1 = _build_manual_review_batch_block(batch_1, 1, batch_1_title)

    messages = [
        "\n\n".join([date_block, summary_block, top_opportunities_block, manual_review_block_1])
    ]

    if batch_2:
        messages.append(_build_manual_review_batch_block(batch_2, 6, "⭐ Manual Review 6-10"))
    if batch_3:
        messages.append(_build_manual_review_batch_block(batch_3, 11, "⭐ Manual Review 11-15"))
    if batch_4:
        messages.append(
            _build_manual_review_batch_block(batch_4, 16, "⭐ Manual Review (Remaining)")
        )

    trailing = "\n\n".join(
        [
            "\n".join(_build_award_intelligence_section(recent_awards)).rstrip(),
            "\n".join(_build_proposal_readiness_section(top_scores, top_readiness)).rstrip(),
            "\n".join(
                _build_ai_advice_section(top_scores, manual_review_dossiers, ignored_count)
            ).rstrip(),
        ]
    )
    messages[-1] = f"{messages[-1]}\n\n{trailing}"

    return messages


def build_manual_review_alert_message(dossier: ManualReviewDossier) -> str:
    """A single immediate alert for one high-scoring Manual Review tender -
    separate from the daily digest's Top-5 summary, so a strong opportunity
    doesn't wait for tomorrow's digest to get the user's attention. Shows
    what's actually publicly viewable vs what needs a supplier login, then
    tells them exactly what to go download and where to put it so the
    uploads/ auto-ingestion pipeline (manual_review/uploads.py) can pick it
    up automatically.
    """
    source_name = _source_name(dossier.source_id)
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


def build_pipeline_status_message(success: bool, run_at: datetime, detail: str) -> str:
    """A short Telegram notice about the SCHEDULED TASK's own outcome -
    distinct from the daily digest's tender content (build_daily_digest_messages).
    Exists to cover the gap a content-only digest can't: if the pipeline
    crashes before a report/digest is ever generated (e.g. a tender site is
    unreachable), nothing else would tell the user their 9am job failed.
    """
    header = "✅ FAIS Daily Task - SUCCESS" if success else "❌ FAIS Daily Task - FAILED"
    return "\n".join(
        [
            header,
            "",
            f"Run time: {run_at.strftime('%d %B %Y, %H:%M')}",
            "",
            detail,
        ]
    )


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
