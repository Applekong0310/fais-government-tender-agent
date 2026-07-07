"""Optional LIVE checks against the real government tender websites.

These are skipped by default because a normal test suite should not depend
on the internet or repeatedly hit a live external site. Run them manually,
occasionally, to confirm the real sites still match what our parsers expect:

    $env:RUN_LIVE_TESTS = "1"
    venv\\Scripts\\python.exe -m pytest tests/monitor/test_live_sources.py -v
"""

import os

import pytest

from fais_agent.monitor.fetcher import fetch_html, fetch_myprocurement_fragments
from fais_agent.monitor.parsers.eperolehan import parse_eperolehan
from fais_agent.monitor.parsers.myprocurement import parse_myprocurement
from fais_agent.monitor.sources import load_tender_sources

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_TESTS") != "1",
    reason="Live network test - set RUN_LIVE_TESTS=1 to run",
)


def test_live_eperolehan_returns_listings():
    source = next(s for s in load_tender_sources() if s.id == "eperolehan")
    html = fetch_html(source.url)
    listings = parse_eperolehan(html, source_id=source.id)
    assert len(listings) > 0
    assert listings[0].title


def test_live_myprocurement_returns_listings():
    source = next(s for s in load_tender_sources() if s.id == "myprocurement")
    fragments = fetch_myprocurement_fragments(
        source.url, source.api_url, max_pages=1, items_per_page=5
    )
    listings = parse_myprocurement(fragments[0], source_id=source.id)
    assert len(listings) > 0
    assert listings[0].tender_ref.startswith("myprocurement:")
