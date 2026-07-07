"""Orchestrates downloading (or flagging for manual review) tender documents."""

from pathlib import Path

import requests

from ..monitor.models import TenderListing
from ..monitor.service import MonitorResult
from ..monitor.sources import TenderSource, load_tender_sources
from . import metadata_store
from .fetcher import fetch_myprocurement_summary_pdf
from .models import (
    STATUS_DOWNLOADED,
    STATUS_FAILED,
    STATUS_MANUAL_REVIEW_NEEDED,
    DownloadRecord,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"


def _safe_filename(tender_ref: str) -> str:
    return tender_ref.replace(":", "_").replace("/", "_").replace("\\", "_")


def _process_eperolehan(listing: TenderListing, source: TenderSource) -> DownloadRecord:
    return DownloadRecord(
        source_id=source.id,
        tender_ref=listing.tender_ref,
        title=listing.title,
        detail_url=listing.detail_url or source.url,
        document_download_status=STATUS_MANUAL_REVIEW_NEEDED,
        error_message=(
            "ePerolehan's document download button requires simulating a "
            "session-based form action, not a plain link - not automated yet. "
            "Check the notice board manually using the title/agency/dates shown."
        ),
    )


def _process_myprocurement(
    listing: TenderListing, source: TenderSource, raw_data_dir: Path
) -> DownloadRecord:
    if not listing.detail_url:
        return DownloadRecord(
            source_id=source.id,
            tender_ref=listing.tender_ref,
            title=listing.title,
            detail_url=None,
            document_download_status=STATUS_MANUAL_REVIEW_NEEDED,
            error_message="No detail_url available for this listing.",
        )

    if not listing.internal_id:
        return DownloadRecord(
            source_id=source.id,
            tender_ref=listing.tender_ref,
            title=listing.title,
            detail_url=listing.detail_url,
            document_download_status=STATUS_MANUAL_REVIEW_NEEDED,
            error_message="No internal procurement id available for this listing.",
        )

    if not source.pdf_generate_url:
        return DownloadRecord(
            source_id=source.id,
            tender_ref=listing.tender_ref,
            title=listing.title,
            detail_url=listing.detail_url,
            document_download_status=STATUS_MANUAL_REVIEW_NEEDED,
            error_message=f"Source '{source.id}' has no pdf_generate_url configured.",
        )

    try:
        pdf_bytes = fetch_myprocurement_summary_pdf(
            listing.detail_url, listing.internal_id, source.pdf_generate_url
        )
    except (requests.RequestException, RuntimeError) as exc:
        return DownloadRecord(
            source_id=source.id,
            tender_ref=listing.tender_ref,
            title=listing.title,
            detail_url=listing.detail_url,
            document_download_status=STATUS_FAILED,
            error_message=str(exc),
        )

    target_dir = raw_data_dir / source.id
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{_safe_filename(listing.tender_ref)}.pdf"
    target_path.write_bytes(pdf_bytes)

    try:
        document_path = str(target_path.relative_to(PROJECT_ROOT))
    except ValueError:
        # raw_data_dir is outside the project root (e.g. a test's tmp_path) -
        # fall back to an absolute path rather than crashing.
        document_path = str(target_path)

    return DownloadRecord(
        source_id=source.id,
        tender_ref=listing.tender_ref,
        title=listing.title,
        detail_url=listing.detail_url,
        document_download_status=STATUS_DOWNLOADED,
        document_path=document_path,
        document_type="generated_summary_pdf",
    )


def process_listing(
    listing: TenderListing,
    source: TenderSource,
    raw_data_dir: Path = DEFAULT_RAW_DATA_DIR,
    metadata_dir: Path = metadata_store.DEFAULT_METADATA_DIR,
    force: bool = False,
) -> DownloadRecord:
    """Downloads a document for one listing, or records why it couldn't.

    Avoids duplicate downloads: if this tender_ref was already successfully
    downloaded, the existing record is returned without re-fetching, unless
    force=True.
    """
    existing_records = metadata_store.load_records(source.id, metadata_dir)
    prior = existing_records.get(listing.tender_ref)
    if prior is not None and prior.document_download_status == STATUS_DOWNLOADED and not force:
        return prior

    if source.parser == "eperolehan_notice_board":
        record = _process_eperolehan(listing, source)
    elif source.parser == "myprocurement_ajax":
        record = _process_myprocurement(listing, source, raw_data_dir)
    else:
        record = DownloadRecord(
            source_id=source.id,
            tender_ref=listing.tender_ref,
            title=listing.title,
            detail_url=listing.detail_url,
            document_download_status=STATUS_MANUAL_REVIEW_NEEDED,
            error_message=f"No downloader implemented for parser type '{source.parser}'.",
        )

    metadata_store.upsert_record(source.id, record, metadata_dir)
    return record


def process_listings(
    listings: list[TenderListing],
    source: TenderSource,
    raw_data_dir: Path = DEFAULT_RAW_DATA_DIR,
    metadata_dir: Path = metadata_store.DEFAULT_METADATA_DIR,
) -> list[DownloadRecord]:
    return [
        process_listing(listing, source, raw_data_dir, metadata_dir) for listing in listings
    ]


def process_monitor_results(
    monitor_results: list[MonitorResult],
    raw_data_dir: Path = DEFAULT_RAW_DATA_DIR,
    metadata_dir: Path = metadata_store.DEFAULT_METADATA_DIR,
) -> dict[str, list[DownloadRecord]]:
    """Runs the downloader over each source's newly found listings.

    Typical use: `process_monitor_results(check_all_sources())`.
    """
    sources_by_id = {source.id: source for source in load_tender_sources()}
    results = {}
    for monitor_result in monitor_results:
        source = sources_by_id[monitor_result.source_id]
        results[monitor_result.source_id] = process_listings(
            monitor_result.new_listings, source, raw_data_dir, metadata_dir
        )
    return results
