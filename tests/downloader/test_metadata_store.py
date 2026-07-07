from fais_agent.downloader import metadata_store
from fais_agent.downloader.models import STATUS_DOWNLOADED, DownloadRecord


def _record(tender_ref="ref-1"):
    return DownloadRecord(
        source_id="test",
        tender_ref=tender_ref,
        title="Sample tender",
        document_download_status=STATUS_DOWNLOADED,
        document_path="data/raw/test/ref-1.pdf",
        document_type="generated_summary_pdf",
    )


def test_load_records_returns_empty_dict_when_no_file(tmp_path):
    assert metadata_store.load_records("test", tmp_path) == {}


def test_save_and_load_round_trip(tmp_path):
    records = {"ref-1": _record()}
    metadata_store.save_records("test", records, tmp_path)

    loaded = metadata_store.load_records("test", tmp_path)
    assert loaded == records


def test_upsert_record_adds_and_updates(tmp_path):
    metadata_store.upsert_record("test", _record("ref-1"), tmp_path)
    metadata_store.upsert_record("test", _record("ref-2"), tmp_path)

    loaded = metadata_store.load_records("test", tmp_path)
    assert set(loaded.keys()) == {"ref-1", "ref-2"}

    updated = _record("ref-1")
    updated = DownloadRecord(**{**updated.to_dict(), "title": "Updated title"})
    metadata_store.upsert_record("test", updated, tmp_path)

    loaded_again = metadata_store.load_records("test", tmp_path)
    assert loaded_again["ref-1"].title == "Updated title"
    assert len(loaded_again) == 2
