"""Orchestrates the Manual Review AI assistant: building dossiers for tenders
that need manual review, and analyzing documents once you upload one.
"""

from pathlib import Path

from ..downloader import metadata_store as download_metadata_store
from ..downloader.models import STATUS_MANUAL_REVIEW_NEEDED
from ..downloader.service import DEFAULT_RAW_DATA_DIR, process_listing
from ..knowledge import DEFAULT_KNOWLEDGE_DIR, load_knowledge_base
from ..matcher.engine import match_tender
from ..matcher.models import MATCH_TYPE_EXACT_MOF_CODE
from ..matcher.relevance import assess_relevance
from ..matcher.service import fetch_all_current_listings
from ..monitor.sources import load_tender_sources
from ..profile import load_capabilities, load_mof_codes, load_tender_keywords
from ..scorer.config import load_agency_preferences
from ..scorer.engine import score_opportunity
from . import storage
from .engine import analyze_text, build_dossier
from .models import DocumentAnalysis, ManualReviewDossier
from .pdf_extract import extract_text


def generate_manual_review_dossiers(
    output_path: Path = storage.DEFAULT_DOSSIERS_PATH,
    raw_data_dir: Path = DEFAULT_RAW_DATA_DIR,
    download_metadata_dir: Path = download_metadata_store.DEFAULT_METADATA_DIR,
    knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR,
) -> list[ManualReviewDossier]:
    """Builds a dossier for every tender that currently needs manual
    document review AND clears the relevance bar for FAIS's event-services
    scope (matcher.relevance.assess_relevance) - Tier A (exact MOF match)
    or Tier B (strong event-service keyword match, no negative keyword).
    A weak/zero-signal or negative-keyword listing (e.g. uniforms,
    cleaning, security services - not our scope) is excluded rather than
    surfaced for a human to filter out manually.
    """
    listings = fetch_all_current_listings()
    sources_by_id = {source.id: source for source in load_tender_sources()}

    our_mof_codes = load_mof_codes()
    capabilities = load_capabilities()
    keyword_map = load_tender_keywords()
    agency_preferences = load_agency_preferences()
    knowledge_base = load_knowledge_base(knowledge_dir)

    dossiers = []
    for listing in listings:
        source = sources_by_id.get(listing.source_id)
        if source is None:
            continue

        record = process_listing(listing, source, raw_data_dir, download_metadata_dir)
        if record.document_download_status != STATUS_MANUAL_REVIEW_NEEDED:
            continue

        # Winning Probability reuses Phase 6's own opportunity_score (MOF
        # match + capability fit + category fit + closing-date urgency,
        # etc.) rather than a second, separate estimate.
        match = match_tender(listing, our_mof_codes, keyword_map)
        opportunity = score_opportunity(match, capabilities, keyword_map, agency_preferences)

        relevance = assess_relevance(
            listing.title, listing.agency,
            has_exact_mof_match=match.match_type == MATCH_TYPE_EXACT_MOF_CODE,
        )
        if not relevance.qualifies_for_manual_review:
            continue

        dossier = build_dossier(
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
        dossiers.append(dossier)

    dossiers.sort(key=lambda dossier: dossier.predicted_match_probability, reverse=True)
    storage.save_dossiers(dossiers, output_path)
    return dossiers


def analyze_uploaded_pdf(
    pdf_path: Path,
    tender_ref: str | None = None,
    dossiers_path: Path = storage.DEFAULT_DOSSIERS_PATH,
    analyses_dir: Path = storage.DEFAULT_ANALYSES_DIR,
    knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR,
) -> DocumentAnalysis:
    """Once you've manually downloaded a tender's PDF (following a
    dossier's download_instructions) and saved it somewhere, point this at
    the file and it reads + analyzes it automatically.

    If tender_ref matches a previously generated dossier, that dossier's
    title/agency context is attached to the result for readability.
    """
    text = extract_text(pdf_path)

    title = None
    source_id = None
    winning_probability = None
    if tender_ref:
        dossier = next(
            (d for d in storage.load_dossiers(dossiers_path) if d.tender_ref == tender_ref), None
        )
        if dossier is not None:
            title = dossier.title
            source_id = dossier.source_id
            # The document doesn't change the tender's category/closing
            # date/agency signal, only our confidence in the MOF match
            # (which refined_match_probability already captures separately)
            # - so carry the dossier's real opportunity_score forward.
            winning_probability = dossier.checklist.winning_probability

    our_mof_codes = load_mof_codes()
    capabilities = load_capabilities()
    keyword_map = load_tender_keywords()
    knowledge_base = load_knowledge_base(knowledge_dir)

    analysis = analyze_text(
        text,
        our_mof_codes,
        capabilities,
        keyword_map,
        tender_ref=tender_ref,
        source_id=source_id,
        title=title,
        pdf_path=str(pdf_path),
        winning_probability=winning_probability,
        knowledge_base=knowledge_base,
    )

    storage.save_analysis(analysis, analyses_dir)
    return analysis
