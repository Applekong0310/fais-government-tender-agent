from fais_agent.monitor import service
from fais_agent.monitor import state as state_module
from fais_agent.monitor.models import TenderListing
from fais_agent.monitor.service import find_new_listings
from fais_agent.monitor.sources import TenderSource


def _listing(ref, title="Sample"):
    return TenderListing(source_id="test", tender_ref=ref, title=title, agency="Agency X")


def test_find_new_listings_all_new_when_nothing_seen():
    listings = [_listing("a"), _listing("b")]
    assert find_new_listings(listings, seen_refs=set()) == listings


def test_find_new_listings_filters_already_seen():
    listings = [_listing("a"), _listing("b"), _listing("c")]
    new = find_new_listings(listings, seen_refs={"a", "c"})
    assert [listing.tender_ref for listing in new] == ["b"]


def test_find_new_listings_none_new_when_all_seen():
    listings = [_listing("a"), _listing("b")]
    assert find_new_listings(listings, seen_refs={"a", "b"}) == []


def test_state_round_trip(tmp_path):
    assert state_module.load_seen_refs("src", tmp_path) == set()
    state_module.save_seen_refs("src", {"x", "y"}, tmp_path)
    assert state_module.load_seen_refs("src", tmp_path) == {"x", "y"}


def test_check_source_for_new_listings_marks_new_then_none(tmp_path, monkeypatch):
    source = TenderSource(
        id="fake",
        name="Fake Source",
        url="https://example.com",
        parser="eperolehan_notice_board",
    )

    call_count = {"n": 0}

    def fake_fetch(_source):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return [_listing("a"), _listing("b")]
        return [_listing("a"), _listing("b"), _listing("c")]

    monkeypatch.setattr(service, "fetch_listings_for_source", fake_fetch)

    first_result = service.check_source_for_new_listings(source, state_dir=tmp_path)
    assert {listing.tender_ref for listing in first_result.new_listings} == {"a", "b"}
    assert first_result.total_fetched == 2

    second_result = service.check_source_for_new_listings(source, state_dir=tmp_path)
    assert {listing.tender_ref for listing in second_result.new_listings} == {"c"}
    assert second_result.total_fetched == 3
