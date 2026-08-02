from fais_agent.matcher import service, storage
from fais_agent.monitor.models import TenderListing
from fais_agent.monitor.sources import TenderSource
from fais_agent.profile.models import MofCode


def _listing(ref, mof_code=None, title="Sample"):
    return TenderListing(
        source_id="src", tender_ref=ref, title=title, agency="Agency", mof_code=mof_code
    )


def test_fetch_all_current_listings_skips_disabled_sources(monkeypatch):
    enabled_source = TenderSource(
        id="a", name="A", url="https://a", parser="eperolehan_notice_board", enabled=True
    )
    disabled_source = TenderSource(
        id="b", name="B", url="https://b", parser="eperolehan_notice_board", enabled=False
    )
    monkeypatch.setattr(
        service, "load_tender_sources", lambda *a, **k: [enabled_source, disabled_source]
    )
    monkeypatch.setattr(
        service, "fetch_listings_for_source", lambda source: [_listing(f"{source.id}:1")]
    )

    listings = service.fetch_all_current_listings()
    assert [listing.tender_ref for listing in listings] == ["a:1"]


def test_match_all_current_tenders_saves_only_matches_above_threshold(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])

    listings = [
        _listing("a", mof_code="221305"),
        _listing("b", mof_code=None, title="NOTHING RELEVANT"),
    ]
    monkeypatch.setattr(service, "fetch_listings_for_source", lambda s: listings)
    monkeypatch.setattr(
        service,
        "load_mof_codes",
        lambda: [MofCode(code="221305", description="Stage setup")],
    )
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})
    monkeypatch.setattr(service, "load_negative_keywords", lambda: [])

    output_path = tmp_path / "matched_tenders.json"
    all_matches = service.match_all_current_tenders(
        min_score_to_save=1, output_path=output_path
    )

    assert len(all_matches) == 2  # every listing is evaluated, including score-0 ones

    saved = storage.load_matches(output_path)
    assert len(saved) == 1  # only the match scoring >= 1 was saved
    assert saved[0].tender_ref == "a"
