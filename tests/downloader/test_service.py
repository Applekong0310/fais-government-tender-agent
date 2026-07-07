import requests

from fais_agent.downloader import metadata_store, service
from fais_agent.downloader.models import (
    STATUS_DOWNLOADED,
    STATUS_FAILED,
    STATUS_MANUAL_REVIEW_NEEDED,
)
from fais_agent.monitor.models import TenderListing
from fais_agent.monitor.sources import TenderSource

EPEROLEHAN_SOURCE = TenderSource(
    id="eperolehan",
    name="ePerolehan Tender Notice",
    url="https://www.eperolehan.gov.my/quotation-tender-notice",
    parser="eperolehan_notice_board",
)

MYPROCUREMENT_SOURCE = TenderSource(
    id="myprocurement",
    name="MyProcurement Tender",
    url="https://myprocurement.treasury.gov.my/advertisements/tender",
    api_url="https://myprocurement.treasury.gov.my/procurements/fetch",
    pdf_generate_url="https://myprocurement.treasury.gov.my/generate-pdf",
    parser="myprocurement_ajax",
)


def _eperolehan_listing():
    return TenderListing(
        source_id="eperolehan",
        tender_ref="eperolehan:abc123",
        title="Sample eperolehan tender",
        agency="Sample Agency",
    )


def _myprocurement_listing(ref="myprocurement:QT1", internal_id=789698):
    return TenderListing(
        source_id="myprocurement",
        tender_ref=ref,
        title="Sample myprocurement tender",
        agency="Sample Ministry",
        detail_url="https://myprocurement.treasury.gov.my/advertisements/tender/abc",
        internal_id=internal_id,
    )


def test_eperolehan_listing_marked_manual_review_needed(tmp_path):
    listing = _eperolehan_listing()
    record = service.process_listing(
        listing, EPEROLEHAN_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )

    assert record.document_download_status == STATUS_MANUAL_REVIEW_NEEDED
    assert record.detail_url == EPEROLEHAN_SOURCE.url
    assert record.error_message

    # metadata was saved for this manual-review item too
    saved = metadata_store.load_records("eperolehan", tmp_path)
    assert saved["eperolehan:abc123"] == record


def test_myprocurement_missing_internal_id_marked_manual_review(tmp_path):
    listing = TenderListing(
        source_id="myprocurement",
        tender_ref="myprocurement:QT2",
        title="No internal id",
        agency="Some Agency",
        detail_url="https://myprocurement.treasury.gov.my/advertisements/tender/xyz",
        internal_id=None,
    )
    record = service.process_listing(
        listing, MYPROCUREMENT_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )
    assert record.document_download_status == STATUS_MANUAL_REVIEW_NEEDED


def test_myprocurement_missing_detail_url_marked_manual_review(tmp_path):
    listing = TenderListing(
        source_id="myprocurement",
        tender_ref="myprocurement:QT3",
        title="No detail url",
        agency="Some Agency",
        detail_url=None,
        internal_id=789698,
    )
    record = service.process_listing(
        listing, MYPROCUREMENT_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )
    assert record.document_download_status == STATUS_MANUAL_REVIEW_NEEDED


def test_myprocurement_successful_download_writes_file_and_record(tmp_path, monkeypatch):
    fake_pdf_bytes = b"%PDF-1.4 fake pdf content"

    def fake_fetch(detail_url, internal_id, generate_pdf_url):
        return fake_pdf_bytes

    monkeypatch.setattr(service, "fetch_myprocurement_summary_pdf", fake_fetch)

    listing = _myprocurement_listing()
    record = service.process_listing(
        listing, MYPROCUREMENT_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )

    assert record.document_download_status == STATUS_DOWNLOADED
    assert record.document_type == "generated_summary_pdf"

    # document_path is relative to the project root, not raw_data_dir - verify the
    # actual file was written under raw_data_dir/<source_id>/
    written_files = list((tmp_path / "myprocurement").glob("*.pdf"))
    assert len(written_files) == 1
    assert written_files[0].read_bytes() == fake_pdf_bytes


def test_myprocurement_avoids_duplicate_download(tmp_path, monkeypatch):
    call_count = {"n": 0}

    def fake_fetch(detail_url, internal_id, generate_pdf_url):
        call_count["n"] += 1
        return b"pdf-bytes"

    monkeypatch.setattr(service, "fetch_myprocurement_summary_pdf", fake_fetch)

    listing = _myprocurement_listing()
    first = service.process_listing(
        listing, MYPROCUREMENT_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )
    second = service.process_listing(
        listing, MYPROCUREMENT_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )

    assert call_count["n"] == 1  # only fetched once
    assert first.document_download_status == STATUS_DOWNLOADED
    assert second == first


def test_myprocurement_force_redownloads(tmp_path, monkeypatch):
    call_count = {"n": 0}

    def fake_fetch(detail_url, internal_id, generate_pdf_url):
        call_count["n"] += 1
        return b"pdf-bytes"

    monkeypatch.setattr(service, "fetch_myprocurement_summary_pdf", fake_fetch)

    listing = _myprocurement_listing()
    service.process_listing(
        listing, MYPROCUREMENT_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )
    service.process_listing(
        listing,
        MYPROCUREMENT_SOURCE,
        raw_data_dir=tmp_path,
        metadata_dir=tmp_path,
        force=True,
    )

    assert call_count["n"] == 2


def test_myprocurement_fetch_timeout_marks_failed_not_raised(tmp_path, monkeypatch):
    def fake_fetch(detail_url, internal_id, generate_pdf_url):
        raise requests.Timeout("simulated timeout")

    monkeypatch.setattr(service, "fetch_myprocurement_summary_pdf", fake_fetch)

    listing = _myprocurement_listing(ref="myprocurement:QTfail")
    record = service.process_listing(
        listing, MYPROCUREMENT_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )

    assert record.document_download_status == STATUS_FAILED
    assert "simulated timeout" in record.error_message


def test_process_listings_batch_returns_one_record_per_listing(tmp_path, monkeypatch):
    monkeypatch.setattr(
        service, "fetch_myprocurement_summary_pdf", lambda *a, **k: b"pdf-bytes"
    )

    listings = [
        _myprocurement_listing(ref="myprocurement:QTa"),
        _myprocurement_listing(ref="myprocurement:QTb"),
    ]
    records = service.process_listings(
        listings, MYPROCUREMENT_SOURCE, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )

    assert len(records) == 2
    assert all(r.document_download_status == STATUS_DOWNLOADED for r in records)
