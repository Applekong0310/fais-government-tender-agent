from dataclasses import dataclass

from fais_agent.intelligence.agency_profile import (
    MIN_OBSERVATIONS_FOR_CONFIDENCE,
    MIN_SIMILAR_FOR_CONFIDENCE,
    agency_behaviour_score,
    build_agency_profile,
    find_similar_historical_tenders,
    historical_pattern_score,
)
from fais_agent.intelligence.history_store import HistoricalTenderRecord
from fais_agent.scorer.config import AgencyPreferences


@dataclass(frozen=True)
class FakeMatch:
    tender_ref: str
    agency: str
    matched_mof_codes: list


def _record(tender_ref, agency="Ministry Of Tourism", mof_codes=("221305",), score=80, recorded_date="2026-07-01"):
    return HistoricalTenderRecord(
        recorded_date=recorded_date,
        tender_ref=tender_ref,
        source_id="myprocurement",
        title="Sample tender",
        agency=agency,
        match_type="exact_mof_code",
        matched_mof_code=mof_codes[0] if mof_codes else None,
        matched_mof_codes=list(mof_codes),
        category="Perkhidmatan",
        closing_date="20/08/2026",
        estimated_value_numeric=50000.0,
        opportunity_score=score,
        tier_label="MUST BID",
    )


EMPTY_PREFS = AgencyPreferences(preferred_agencies=[], avoid_agencies=[])


def test_build_agency_profile_no_history_returns_zero_observations():
    profile = build_agency_profile("Ministry Of Tourism", [])
    assert profile.observation_count == 0
    assert profile.avg_opportunity_score is None
    assert profile.avg_estimated_value is None


def test_build_agency_profile_aggregates_matching_agency_only():
    history = [
        _record("a", agency="Ministry Of Tourism", score=80),
        _record("b", agency="Ministry Of Tourism", score=90),
        _record("c", agency="Some Other Agency", score=10),
    ]
    profile = build_agency_profile("ministry of tourism", history)  # case-insensitive

    assert profile.observation_count == 2
    assert profile.avg_opportunity_score == 85
    assert profile.matched_mof_codes == {"221305": 2}


def test_agency_behaviour_score_manual_preferred_wins_first():
    prefs = AgencyPreferences(preferred_agencies=["MINISTRY OF TOURISM"], avoid_agencies=[])
    profile = build_agency_profile("Ministry Of Tourism", [])

    score, note = agency_behaviour_score("Ministry Of Tourism", prefs, profile)

    assert score == 100
    assert "preferred" in note.lower()


def test_agency_behaviour_score_manual_avoid_wins_first():
    prefs = AgencyPreferences(preferred_agencies=[], avoid_agencies=["MINISTRY OF SLOW PAYERS"])
    profile = build_agency_profile("Ministry Of Slow Payers", [])

    score, note = agency_behaviour_score("Ministry Of Slow Payers", prefs, profile)

    assert score == 0
    assert "avoid" in note.lower()


def test_agency_behaviour_score_insufficient_history_stays_neutral():
    history = [_record(str(i)) for i in range(MIN_OBSERVATIONS_FOR_CONFIDENCE - 1)]
    profile = build_agency_profile("Ministry Of Tourism", history)

    score, note = agency_behaviour_score("Ministry Of Tourism", EMPTY_PREFS, profile)

    assert score == 50
    assert "insufficient historical data" in note.lower()


def test_agency_behaviour_score_scales_with_real_history():
    history = [_record(str(i), score=90) for i in range(MIN_OBSERVATIONS_FOR_CONFIDENCE + 2)]
    profile = build_agency_profile("Ministry Of Tourism", history)

    score, note = agency_behaviour_score("Ministry Of Tourism", EMPTY_PREFS, profile)

    assert score > 50
    assert score <= 90  # never reaches the manual-override ceiling of 100
    assert "historical observation" in note.lower()


def test_find_similar_historical_tenders_matches_agency_and_mof_code():
    history = [
        _record("a", agency="Ministry Of Tourism", mof_codes=("221305",)),
        _record("b", agency="Ministry Of Tourism", mof_codes=("030201",)),  # no MOF overlap
        _record("c", agency="Other Agency", mof_codes=("221305",)),  # no agency match
        _record("self", agency="Ministry Of Tourism", mof_codes=("221305",)),  # excluded (self)
    ]
    match = FakeMatch(tender_ref="self", agency="Ministry Of Tourism", matched_mof_codes=["221305"])

    similar = find_similar_historical_tenders(match, history)

    assert [r.tender_ref for r in similar] == ["a"]


def test_historical_pattern_score_insufficient_data_is_neutral():
    similar = [_record(str(i)) for i in range(MIN_SIMILAR_FOR_CONFIDENCE - 1)]
    score, note = historical_pattern_score(similar)

    assert score == 50
    assert "insufficient historical data" in note.lower()


def test_historical_pattern_score_scales_with_similar_tenders():
    similar = [_record(str(i), score=80) for i in range(MIN_SIMILAR_FOR_CONFIDENCE + 1)]
    score, note = historical_pattern_score(similar)

    assert score == 80
    assert "similar historical tender" in note.lower()
