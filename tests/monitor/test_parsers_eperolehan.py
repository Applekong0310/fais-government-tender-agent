from pathlib import Path

from fais_agent.monitor.parsers.eperolehan import parse_eperolehan

FIXTURE = Path(__file__).parent / "fixtures" / "eperolehan_sample.html"


def test_parse_eperolehan_extracts_only_advertised_tab():
    html = FIXTURE.read_text(encoding="utf-8")
    listings = parse_eperolehan(html, source_id="eperolehan")

    assert len(listings) == 2
    assert all(listing.source_id == "eperolehan" for listing in listings)

    first = listings[0]
    assert "HOSPITAL TAMBUNAN" in first.title
    assert first.agency.startswith("JKN SABAH")
    assert first.advertised_date == "07/07/2026 12:00 PM"
    assert first.closing_date == "23/07/2026 12:00 PM"
    assert first.mof_code is None
    assert first.detail_url is None

    assert not any("SHOULD NOT BE PARSED" in listing.title for listing in listings)


def test_parse_eperolehan_tender_ref_is_stable_across_runs():
    html = FIXTURE.read_text(encoding="utf-8")
    first_pass = parse_eperolehan(html)
    second_pass = parse_eperolehan(html)
    assert [listing.tender_ref for listing in first_pass] == [
        listing.tender_ref for listing in second_pass
    ]


def test_parse_eperolehan_no_tabs_returns_empty_list():
    assert parse_eperolehan("<html><body>no tabs here</body></html>") == []
