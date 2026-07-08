"""Orchestrates a full daily run: fetch, match, score, attempt downloads,
then render and save the executive report.
"""

from datetime import date
from pathlib import Path

from ..downloader import metadata_store as download_metadata_store
from ..downloader.models import STATUS_MANUAL_REVIEW_NEEDED
from ..downloader.service import DEFAULT_RAW_DATA_DIR, process_listing
from ..knowledge import CompanyKnowledgeBase, DEFAULT_KNOWLEDGE_DIR, load_knowledge_base
from ..manual_review.engine import build_dossier
from ..manual_review.models import ManualReviewDossier
from ..matcher import storage as matcher_storage
from ..matcher.engine import match_tenders
from ..matcher.models import TenderMatch
from ..matcher.service import fetch_all_current_listings
from ..monitor.sources import load_tender_sources
from ..notifier.config import DEFAULT_ENV_PATH, DEFAULT_NOTIFICATIONS_CONFIG_PATH
from ..notifier.service import send_daily_report_notification
from ..profile import load_capabilities, load_mof_codes, load_tender_keywords
from ..scorer import storage as scorer_storage
from ..scorer.config import load_agency_preferences
from ..scorer.engine import score_opportunity
from ..scorer.service import score_matches
from .engine import HIGH_PRIORITY_MIN_SCORE, render_report

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_REPORTS_DIR = PROJECT_ROOT / "reports"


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
    document review - not just ones that already scored a confident match,
    since a human checking a weak-match tender by hand benefits most from a
    probability estimate instead of silence (same reasoning as Phase 8).
    """
    dossiers = []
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
            )
        )
    dossiers.sort(key=lambda dossier: dossier.predicted_match_probability, reverse=True)
    return dossiers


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
) -> Path:
    """Runs the full pipeline fresh (Phases 3, 5, 6, 4) and writes the
    executive report to reports/YYYY-MM-DD-executive-report.md.
    """
    today = today or date.today()

    listings = fetch_all_current_listings()
    sources_by_id = {source.id: source for source in load_tender_sources()}

    our_mof_codes = load_mof_codes()
    capabilities = load_capabilities()
    keyword_map = load_tender_keywords()
    agency_preferences = load_agency_preferences()
    knowledge_base = load_knowledge_base(knowledge_dir)
    matches = match_tenders(listings, our_mof_codes, keyword_map)
    matches_by_ref = {match.tender_ref: match for match in matches}
    matcher_storage.save_matches([m for m in matches if m.score > 0], matched_tenders_path)

    scores = score_matches(matches)
    scores.sort(key=lambda score: score.opportunity_score, reverse=True)
    scorer_storage.save_scores(scores, scored_opportunities_path)

    manual_review_dossiers = _collect_manual_review_dossiers(
        listings, matches_by_ref, sources_by_id, raw_data_dir, download_metadata_dir,
        our_mof_codes, capabilities, keyword_map, agency_preferences, knowledge_base,
    )

    report_text = render_report(
        report_date=today,
        total_scanned=len(listings),
        scores=scores,
        manual_review_dossiers=manual_review_dossiers,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{today.isoformat()}-executive-report.md"
    output_path.write_text(report_text, encoding="utf-8")

    high_priority_count = len([s for s in scores if s.opportunity_score >= HIGH_PRIORITY_MIN_SCORE])
    send_daily_report_notification(
        report_date=today,
        total_scanned=len(listings),
        matched_count=len(scores),
        high_priority_count=high_priority_count,
        manual_review_count=len(manual_review_dossiers),
        top_scores=scores[:3],
        report_path=output_path,
        config_path=telegram_config_path,
        env_path=telegram_env_path,
    )

    return output_path
