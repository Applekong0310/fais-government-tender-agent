"""Orchestrates a full daily run: fetch, match, score, attempt downloads,
then render and save the executive report.
"""

import logging
from datetime import date
from pathlib import Path

from ..awards import DEFAULT_AWARDS_PATH, load_awards
from ..downloader import metadata_store as download_metadata_store
from ..downloader.models import STATUS_MANUAL_REVIEW_NEEDED
from ..downloader.service import DEFAULT_RAW_DATA_DIR, process_listing
from ..knowledge import CompanyKnowledgeBase, DEFAULT_KNOWLEDGE_DIR, load_knowledge_base
from ..manual_review import storage as manual_review_storage
from ..manual_review.engine import assess_readiness, build_dossier, build_requirements_checklist
from ..manual_review.models import ManualReviewDossier, TenderReadiness
from ..manual_review.uploads import DEFAULT_UPLOADS_DIR, process_uploads_folder
from ..matcher import storage as matcher_storage
from ..matcher.engine import match_tenders
from ..matcher.models import (
    MATCH_TYPE_EXACT_MOF_CODE,
    MATCH_TYPE_KEYWORD,
    MATCH_TYPE_NO_MATCH,
    TenderMatch,
)
from ..matcher.relevance import assess_relevance
from ..matcher.service import fetch_all_current_listings
from ..monitor.sources import load_tender_sources
from ..notifier.config import DEFAULT_ENV_PATH, DEFAULT_NOTIFICATIONS_CONFIG_PATH
from ..notifier.service import send_daily_report_notification, send_manual_review_alerts
from ..profile import load_capabilities, load_mof_codes, load_tender_keywords
from ..scorer import storage as scorer_storage
from ..scorer.config import load_agency_preferences
from ..scorer.engine import score_opportunity
from ..scorer.models import OpportunityScore
from ..scorer.service import score_matches
from .engine import HIGH_PRIORITY_MIN_SCORE, render_report
from .excel_export import render_report_to_excel
from .pdf_export import render_report_to_pdf

# How many of the best-scoring opportunities get full Proposal Readiness
# detail in the Telegram digest - readiness is estimated from title/agency
# text (same methodology as Manual Review dossiers), computed fresh here
# since a matched opportunity doesn't necessarily have a dossier (e.g. its
# document already auto-downloaded successfully).
TOP_OPPORTUNITIES_READINESS_LIMIT = 5

# Telegram must not show tenders scoring below this unless there's an
# exact MOF code match - matches scorer.engine's "Worth Reviewing" tier
# floor (50), so anything shown is at least worth a look; "Low Priority"/
# "Ignore" tenders (below 50) never reach the digest.
TELEGRAM_MIN_OPPORTUNITY_SCORE = 50

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REPORTS_DIR = PROJECT_ROOT / "reports"

logger = logging.getLogger(__name__)


def _collect_manual_review_dossiers(
    listings,
    matches_by_ref: dict[str, TenderMatch],
    sources_by_id,
    raw_data_dir: Path,
    metadata_dir: Path,
    our_mof_codes,
    capabilities,
    keyword_map,
    agency_preferences,
    knowledge_base: CompanyKnowledgeBase,
) -> list[ManualReviewDossier]:
    """Builds a Manual Review AI dossier for every listing that needs manual
    document review AND clears the relevance bar for FAIS's event-services
    scope (matcher.relevance.assess_relevance) - Tier A (exact MOF match)
    or Tier B (strong event-service keyword match, no negative keyword).
    Previously EVERY listing needing manual review got a dossier
    regardless of relevance (Phase 8's original reasoning: "a human
    benefits from an estimate instead of silence") - that's exactly what
    let uniform/cleaning/security tenders with an irrelevant Kod Bidang
    flood the Telegram digest, so Tier C/D listings are now excluded here
    rather than surfaced and left for a human to filter out manually.
    """
    dossiers = []
    excluded_count = 0
    excluded_negative_keyword_count = 0
    excluded_weak_signal_count = 0
    for listing in listings:
        source = sources_by_id.get(listing.source_id)
        if source is None:
            continue
        record = process_listing(listing, source, raw_data_dir, metadata_dir)
        if record.document_download_status != STATUS_MANUAL_REVIEW_NEEDED:
            continue

        # Winning Probability reuses Phase 6's own opportunity_score rather
        # than a second, separate estimate.
        match = matches_by_ref[listing.tender_ref]
        opportunity = score_opportunity(match, capabilities, keyword_map, agency_preferences)

        relevance = assess_relevance(
            listing.title, listing.agency,
            has_exact_mof_match=match.match_type == MATCH_TYPE_EXACT_MOF_CODE,
        )
        if not relevance.qualifies_for_manual_review:
            excluded_count += 1
            if relevance.detected_negative_keywords:
                excluded_negative_keyword_count += 1
            else:
                excluded_weak_signal_count += 1
            continue

        dossiers.append(
            build_dossier(
                source_id=listing.source_id,
                tender_ref=listing.tender_ref,
                title=listing.title,
                agency=listing.agency,
                detail_url=record.detail_url,
                why_manual_review=record.error_message or "Manual review required.",
                our_mof_codes=our_mof_codes,
                capabilities=capabilities,
                keyword_map=keyword_map,
                winning_probability=opportunity.opportunity_score,
                knowledge_base=knowledge_base,
                closing_date=opportunity.closing_date,
                recommended_action=opportunity.recommended_action,
                relevance=relevance,
            )
        )
    dossiers.sort(key=lambda dossier: dossier.predicted_match_probability, reverse=True)
    if excluded_count:
        logger.info(
            "%d listing(s) excluded from Manual Review as not relevant to our event-services "
            "scope (%d negative-keyword match(es), %d below the event-relevance threshold).",
            excluded_count, excluded_negative_keyword_count, excluded_weak_signal_count,
        )
    return dossiers


def _build_opportunity_readiness(
    top_scores: list[OpportunityScore], knowledge_base: CompanyKnowledgeBase
) -> list[TenderReadiness]:
    """Estimates Proposal Readiness for each of the best-scoring opportunities,
    the same way a Manual Review dossier's readiness is estimated (title +
    agency text run through build_requirements_checklist/assess_readiness) -
    necessary because a high-scoring opportunity doesn't always have a
    dossier (e.g. MyProcurement's summary PDF already auto-downloaded, so no
    manual review was ever needed for it).
    """
    readiness_list = []
    for score in top_scores:
        haystack = f"{score.title} {score.agency}"
        checklist = build_requirements_checklist(haystack, score.opportunity_score)
        readiness_list.append(assess_readiness(checklist, knowledge_base))
    return readiness_list


def generate_daily_report(
    today: date | None = None,
    output_dir: Path = DEFAULT_REPORTS_DIR,
    raw_data_dir: Path = DEFAULT_RAW_DATA_DIR,
    download_metadata_dir: Path = download_metadata_store.DEFAULT_METADATA_DIR,
    matched_tenders_path: Path = matcher_storage.DEFAULT_OUTPUT_PATH,
    scored_opportunities_path: Path = scorer_storage.DEFAULT_OUTPUT_PATH,
    telegram_config_path: Path = DEFAULT_NOTIFICATIONS_CONFIG_PATH,
    telegram_env_path: Path = DEFAULT_ENV_PATH,
    knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR,
    manual_review_dossiers_path: Path = manual_review_storage.DEFAULT_DOSSIERS_PATH,
    manual_review_analyses_dir: Path = manual_review_storage.DEFAULT_ANALYSES_DIR,
    uploads_dir: Path = DEFAULT_UPLOADS_DIR,
    awards_path: Path = DEFAULT_AWARDS_PATH,
) -> Path:
    """Runs the full pipeline fresh (Phases 3, 5, 6, 4) and writes the
    executive report to reports/YYYY-MM-DD-executive-report.md. Also
    processes uploads/ (any manually downloaded tender documents dropped
    there since the last run) and sends an immediate Telegram alert for any
    newly-found high-scoring Manual Review tender that still needs its
    documents downloaded.
    """
    today = today or date.today()
    logger.info("Daily pipeline started for %s", today.isoformat())

    logger.info("Monitoring tender sources...")
    listings = fetch_all_current_listings()
    sources_by_id = {source.id: source for source in load_tender_sources()}
    logger.info("Fetched %d tender listing(s).", len(listings))

    our_mof_codes = load_mof_codes()
    capabilities = load_capabilities()
    keyword_map = load_tender_keywords()
    agency_preferences = load_agency_preferences()
    knowledge_base = load_knowledge_base(knowledge_dir)

    logger.info("Matching tenders against MOF codes...")
    matches = match_tenders(listings, our_mof_codes, keyword_map)
    matches_by_ref = {match.tender_ref: match for match in matches}
    matcher_storage.save_matches([m for m in matches if m.score > 0], matched_tenders_path)
    exact_match_count = len([m for m in matches if m.match_type == MATCH_TYPE_EXACT_MOF_CODE])
    ai_estimated_match_count = len([m for m in matches if m.match_type == MATCH_TYPE_KEYWORD])
    ignored_count = len([m for m in matches if m.match_type == MATCH_TYPE_NO_MATCH])
    logger.info(
        "%d exact MOF match(es), %d AI-estimated match(es), %d ignored.",
        exact_match_count, ai_estimated_match_count, ignored_count,
    )

    logger.info("Scoring opportunities...")
    scores = score_matches(matches)
    scores.sort(key=lambda score: score.opportunity_score, reverse=True)
    scorer_storage.save_scores(scores, scored_opportunities_path)
    logger.info("Scored %d opportunity/opportunities.", len(scores))

    logger.info("Attempting document downloads and building manual review dossiers...")
    manual_review_dossiers = _collect_manual_review_dossiers(
        listings, matches_by_ref, sources_by_id, raw_data_dir, download_metadata_dir,
        our_mof_codes, capabilities, keyword_map, agency_preferences, knowledge_base,
    )
    logger.info("%d tender(s) flagged for manual review.", len(manual_review_dossiers))
    manual_review_storage.save_dossiers(manual_review_dossiers, manual_review_dossiers_path)

    report_text = render_report(
        report_date=today,
        total_scanned=len(listings),
        scores=scores,
        manual_review_dossiers=manual_review_dossiers,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{today.isoformat()}-executive-report.md"
    output_path.write_text(report_text, encoding="utf-8")
    logger.info("Executive report written to %s", output_path)

    # PDF/Excel are sent to Telegram as document attachments INSTEAD of a
    # local file path as text (a "C:\Users\..." path is meaningless, and
    # reveals local machine details, to anyone reading it in Telegram).
    # Generation failures must never break the report itself, so a broken
    # renderer just means those two attachments are skipped, not a crash.
    pdf_path: Path | None = None
    try:
        pdf_path = render_report_to_pdf(
            report_text, output_dir / f"{today.isoformat()}-executive-report.pdf"
        )
        logger.info("Executive report PDF written to %s", pdf_path)
    except Exception as exc:  # noqa: BLE001 - a broken PDF render must never fail the report
        logger.warning("Rendering the report to PDF failed: %s", exc)

    excel_path: Path | None = None
    try:
        excel_path = render_report_to_excel(
            scores, manual_review_dossiers, output_dir / f"{today.isoformat()}-executive-report.xlsx"
        )
        logger.info("Executive report Excel written to %s", excel_path)
    except Exception as exc:  # noqa: BLE001 - a broken Excel render must never fail the report
        logger.warning("Rendering the report to Excel failed: %s", exc)

    high_priority_count = len([s for s in scores if s.opportunity_score >= HIGH_PRIORITY_MIN_SCORE])
    # Telegram must not show a weak/irrelevant-scope opportunity just
    # because it happened to be the best available that day - only an
    # exact MOF code match (authoritative) or a genuinely strong
    # opportunity_score clears the bar for the digest.
    telegram_eligible_scores = [
        s for s in scores
        if s.match_type == MATCH_TYPE_EXACT_MOF_CODE or s.opportunity_score >= TELEGRAM_MIN_OPPORTUNITY_SCORE
    ]
    top_scores = telegram_eligible_scores[:TOP_OPPORTUNITIES_READINESS_LIMIT]
    top_readiness = _build_opportunity_readiness(top_scores, knowledge_base)
    recent_awards = load_awards(awards_path)
    try:
        notification_results = send_daily_report_notification(
            report_date=today,
            total_scanned=len(listings),
            matched_count=len(scores),
            exact_match_count=exact_match_count,
            ai_estimated_match_count=ai_estimated_match_count,
            ignored_count=ignored_count,
            high_priority_count=high_priority_count,
            manual_review_dossiers=manual_review_dossiers,
            top_scores=top_scores,
            top_readiness=top_readiness,
            recent_awards=recent_awards,
            report_pdf_path=pdf_path,
            report_excel_path=excel_path,
            config_path=telegram_config_path,
            env_path=telegram_env_path,
        )
        sent_count = sum(1 for r in notification_results if r.sent)
        logger.info("%d/%d Telegram digest message(s)/attachment(s) sent.", sent_count, len(notification_results))
        for result in notification_results:
            if not result.sent:
                logger.warning("Telegram send failed: %s", result.reason)
    except Exception as exc:  # noqa: BLE001 - a notification problem must never fail the report
        logger.warning("Telegram notification raised an unexpected error: %s", exc)

    logger.info("Processing uploads/ for manually downloaded tender documents...")
    try:
        upload_results = process_uploads_folder(
            uploads_dir=uploads_dir,
            dossiers_path=manual_review_dossiers_path,
            analyses_dir=manual_review_analyses_dir,
            knowledge_dir=knowledge_dir,
        )
        for result in upload_results:
            logger.info("Uploads: %s - %s", result.folder_name, result.detail)
    except Exception as exc:  # noqa: BLE001 - uploads processing must never fail the report
        logger.warning("Uploads processing raised an unexpected error: %s", exc)

    logger.info("Sending Manual Review alerts for high-scoring tenders...")
    try:
        alert_results = send_manual_review_alerts(
            manual_review_dossiers,
            analyses_dir=manual_review_analyses_dir,
            config_path=telegram_config_path,
            env_path=telegram_env_path,
        )
        sent_count = sum(1 for r in alert_results if r.sent)
        logger.info("%d Manual Review alert(s) sent.", sent_count)
    except Exception as exc:  # noqa: BLE001 - alerts must never fail the report
        logger.warning("Manual Review alerts raised an unexpected error: %s", exc)

    logger.info("Daily pipeline finished successfully for %s", today.isoformat())
    return output_path
