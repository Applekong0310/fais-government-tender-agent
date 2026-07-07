from fais_agent.matcher import storage
from fais_agent.matcher.models import MATCH_TYPE_EXACT_MOF_CODE, TenderMatch


def _match(tender_ref="test:1", score=100):
    return TenderMatch(
        source_id="test",
        tender_ref=tender_ref,
        title="Sample tender",
        agency="Sample Agency",
        tender_mof_code="221305",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=score,
        matched_mof_code="221305",
        matched_mof_description="Stage / exhibition / carnival / event setup",
        matched_keywords=[],
        reason="Exact MOF code match: 221305.",
    )


def test_load_matches_returns_empty_list_when_no_file(tmp_path):
    assert storage.load_matches(tmp_path / "matched_tenders.json") == []


def test_save_and_load_round_trip(tmp_path):
    output_path = tmp_path / "matched_tenders.json"
    matches = [_match("a", 100), _match("b", 55)]

    storage.save_matches(matches, output_path)
    loaded = storage.load_matches(output_path)

    assert loaded == matches


def test_save_creates_parent_directories(tmp_path):
    output_path = tmp_path / "nested" / "dir" / "matched_tenders.json"
    storage.save_matches([_match()], output_path)

    assert output_path.exists()
