from fais_agent.matcher.models import (
    MATCH_TYPE_EXACT_MOF_CODE,
    MATCH_TYPE_KEYWORD,
    MATCH_TYPE_NO_MATCH,
    TenderMatch,
)
from fais_agent.scorer import service, storage


def _match(tender_ref, score, match_type=MATCH_TYPE_EXACT_MOF_CODE):
    return TenderMatch(
        source_id="test",
        tender_ref=tender_ref,
        title="Sample tender",
        agency="Sample Agency",
        tender_mof_code="221305" if score else None,
        match_type=match_type,
        score=score,
        matched_mof_code="221305" if score else None,
        matched_mof_description="Stage setup" if score else None,
        matched_keywords=[],
        reason="reason",
        closing_date=None,
        category=None,
    )


def test_score_matches_filters_out_zero_score_matches():
    matches = [
        _match("a", 100),
        _match("b", 0, match_type=MATCH_TYPE_NO_MATCH),
    ]
    scores = service.score_matches(matches)

    assert len(scores) == 1
    assert scores[0].tender_ref == "a"


def test_score_all_current_opportunities_saves_sorted_and_filtered(tmp_path, monkeypatch):
    # "low" is a realistic keyword-only match (score 40, not an exact MOF
    # code match) - an exact match would hit EXACT_MOF_MATCH_SCORE_FLOOR
    # and could tie with "high", masking the sort-order assertion below.
    matches = [
        _match("low", 40, match_type=MATCH_TYPE_KEYWORD),
        _match("high", 100),
        _match("zero", 0, match_type=MATCH_TYPE_NO_MATCH),
    ]
    monkeypatch.setattr(service, "match_all_current_tenders", lambda: matches)

    output_path = tmp_path / "scored_opportunities.json"
    results = service.score_all_current_opportunities(output_path=output_path)

    assert [r.tender_ref for r in results] == ["high", "low"]  # sorted best-first, zero excluded

    saved = storage.load_scores(output_path)
    assert [s.tender_ref for s in saved] == ["high", "low"]
