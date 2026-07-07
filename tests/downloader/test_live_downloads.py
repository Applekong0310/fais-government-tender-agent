"""Optional LIVE check against the real MyProcurement site.

Skipped by default - run manually with:
    $env:RUN_LIVE_TESTS = "1"
    venv\\Scripts\\python.exe -m pytest tests/downloader/test_live_downloads.py -v
"""

import os

import pytest

from fais_agent.downloader import service
from fais_agent.downloader.models import STATUS_DOWNLOADED
from fais_agent.monitor.fetcher import fetch_myprocurement_fragments
from fais_agent.monitor.parsers.myprocurement import parse_myprocurement
from fais_agent.monitor.sources import load_tender_sources

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_TESTS") != "1",
    reason="Live network test - set RUN_LIVE_TESTS=1 to run",
)


def test_live_myprocurement_download_writes_real_pdf(tmp_path):
    source = next(s for s in load_tender_sources() if s.id == "myprocurement")
    fragments = fetch_myprocurement_fragments(
        source.url, source.api_url, max_pages=1, items_per_page=5
    )
    listings = parse_myprocurement(fragments[0], source_id=source.id)
    assert listings, "expected at least one live listing to test against"

    record = service.process_listing(
        listings[0], source, raw_data_dir=tmp_path, metadata_dir=tmp_path
    )

    assert record.document_download_status == STATUS_DOWNLOADED
    written_files = list((tmp_path / "myprocurement").glob("*.pdf"))
    assert len(written_files) == 1
    assert written_files[0].stat().st_size > 0
