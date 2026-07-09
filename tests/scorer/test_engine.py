from datetime import date

from fais_agent.matcher.models import (
    MATCH_TYPE_EXACT_MOF_CODE,
    MATCH_TYPE_KEYWORD,
    MATCH_TYPE_NO_MATCH,
    TenderMatch,
)
from fais_agent.profile.models import Capability
from fais_agent.scorer.config import AgencyPreferences
from fais_agent.scorer.engine import (
    EXACT_MOF_MATCH_SCORE_FLOOR,
    _category_fit_score,
    score_opportunity,
)
from fais_agent.scorer.models import RISK_HIGH, RISK_LOW

TODAY = date(2026, 7, 8)

CAPABILITIES = [
    Capability(id="stage_setup", name="Stage setup"),
    Capability(id="exhibition_setup", name="Exhibition setup"),
    Capability(id="audio_visual", name="Audio visual"),
]
KEYWORD_MAP = {
    "221305": ["stage setup", "exhibition setup", "carnival setup"],
    "221304": ["audio visual", "av equipment"],
}
NO_PREFERENCES = AgencyPreferences(preferred_agencies=[], avoid_agencies=[])


def _match(**overrides):
    defaults = dict(
        source_id="test",
        tender_ref="test:1",
        title="Sample tender",
        agency="Sample Agency",
        tender_mof_code=None,
        match_type=MATCH_TYPE_NO_MATCH,
        score=0,
        matched_mof_code=None,
        matched_mof_description=None,
        matched_keywords=[],
        reason="",
        closing_date=None,
        detail_url=None,
        category=None,
    )
    defaults.update(overrides)
    return TenderMatch(**defaults)


def test_exact_match_with_all_signals_aligned_scores_five_stars():
    # Every factor pulling the same direction: exact code match, title hits
    # multiple capabilities/event keywords, ideal category, preferred
    # agency, comfortable closing window.
    preferences = AgencyPreferences(preferred_agencies=["GOOD AGENCY"], avoid_agencies=[])
    match = _match(
        title="TENDER FOR STAGE SETUP, EXHIBITION SETUP AND AUDIO VISUAL AT NATIONAL EVENT",
        agency="Good Agency",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        matched_mof_code="221305",
        category="Perkhidmatan",
        closing_date="20/07/2026",  # 12 days from TODAY - ideal window
    )
    result = score_opportunity(match, CAPABILITIES, KEYWORD_MAP, preferences, today=TODAY)

    assert result.opportunity_score >= 85
    assert result.star_rating == "★★★★★"
    assert result.tier_label == "Must Bid"
    assert result.risk_level == RISK_LOW
    assert result.days_remaining == 12
    assert "Must Bid" in result.recommended_action
    assert str(result.opportunity_score) in result.score_reason


def test_exact_mof_match_never_scores_below_the_floor():
    # "Always use MOF codes as highest priority" - an exact MOF code match
    # is the government portal itself confirming the category fit, so it
    # must never be diluted below EXACT_MOF_MATCH_SCORE_FLOOR by weaker
    # secondary factors (e.g. a generic/Malay-language title that doesn't
    # literally contain any of our English capability names).
    match = _match(
        title="Perkhidmatan Am Bagi Sekolah",  # no capability/event keywords at all
        agency="Unknown Agency",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        matched_mof_code="221305",
        category=None,
        closing_date=None,
    )
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)

    assert result.opportunity_score >= EXACT_MOF_MATCH_SCORE_FLOOR
    assert result.tier_label in ("Highly Recommended", "Must Bid")


def test_no_match_scores_low_and_ignore_tier():
    match = _match(title="COMPLETELY UNRELATED PROCUREMENT", match_type=MATCH_TYPE_NO_MATCH, score=0)
    result = score_opportunity(match, CAPABILITIES, KEYWORD_MAP, NO_PREFERENCES, today=TODAY)

    assert result.star_rating == "★☆☆☆☆"
    assert result.tier_label == "Ignore"
    assert "Ignore" in result.recommended_action


def test_already_closed_tender_flagged_and_not_recommended():
    match = _match(
        title="STAGE SETUP TENDER",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        closing_date="01/07/2026",  # 7 days AGO relative to TODAY
    )
    result = score_opportunity(match, CAPABILITIES, KEYWORD_MAP, NO_PREFERENCES, today=TODAY)

    assert result.days_remaining == -7
    assert result.factor_scores["submission_urgency"] == 0
    assert "already passed" in result.recommended_action


def test_very_urgent_closing_date_flagged_high_risk_and_urgent_action():
    match = _match(
        title="STAGE SETUP TENDER",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        closing_date="09/07/2026",  # 1 day from TODAY
    )
    result = score_opportunity(match, CAPABILITIES, KEYWORD_MAP, NO_PREFERENCES, today=TODAY)

    assert result.risk_level == RISK_HIGH
    assert "Urgent" in result.recommended_action


def test_category_fit_perkhidmatan_scores_higher_than_kerja():
    # category_fit is no longer a separately-weighted factor (folded into
    # positive_reasons instead), but the underlying classification is
    # still used and worth testing directly.
    assert _category_fit_score("Perkhidmatan") > _category_fit_score("Kerja")


def test_category_fit_matches_compound_real_world_category_values():
    # Real MyProcurement data uses compound category names, e.g.
    # "Perkhidmatan Bukan Perunding" (Non-Consulting Services), not just
    # the plain root word "Perkhidmatan".
    assert _category_fit_score("Perkhidmatan Bukan Perunding") == 100


def test_unknown_category_is_neutral():
    assert _category_fit_score(None) == 50


def test_perkhidmatan_category_adds_a_positive_reason():
    match = _match(category="Perkhidmatan", match_type=MATCH_TYPE_EXACT_MOF_CODE, score=100)
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)
    assert any("Perkhidmatan" in reason for reason in result.positive_reasons)


def test_capability_match_scores_higher_with_matching_title():
    relevant = _match(title="TENDER FOR STAGE SETUP AND AUDIO VISUAL SERVICES")
    irrelevant = _match(title="TENDER FOR MEDICAL SUPPLIES")

    relevant_result = score_opportunity(relevant, CAPABILITIES, {}, NO_PREFERENCES, today=TODAY)
    irrelevant_result = score_opportunity(irrelevant, CAPABILITIES, {}, NO_PREFERENCES, today=TODAY)

    assert (
        relevant_result.factor_scores["capability_match"]
        > irrelevant_result.factor_scores["capability_match"]
    )


def test_preferred_agency_scores_higher_than_avoided_agency():
    preferences = AgencyPreferences(
        preferred_agencies=["MINISTRY OF GOOD PAYERS"], avoid_agencies=["MINISTRY OF SLOW PAYERS"]
    )
    preferred = _match(agency="Ministry of Good Payers")
    avoided = _match(agency="Ministry of Slow Payers")

    preferred_result = score_opportunity(preferred, [], {}, preferences, today=TODAY)
    avoided_result = score_opportunity(avoided, [], {}, preferences, today=TODAY)

    assert preferred_result.factor_scores["agency_history"] == 100
    assert avoided_result.factor_scores["agency_history"] == 0


def test_agency_history_is_neutral_when_no_preference_recorded():
    match = _match(agency="Some Unrecorded Agency")
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)
    assert result.factor_scores["agency_history"] == 50


def test_keyword_match_type_is_never_low_risk():
    match = _match(
        title="STAGE SETUP TENDER",
        match_type=MATCH_TYPE_KEYWORD,
        score=55,
        matched_mof_code="221305",
        closing_date="30/07/2026",  # plenty of time
    )
    result = score_opportunity(match, CAPABILITIES, KEYWORD_MAP, NO_PREFERENCES, today=TODAY)

    # only an authoritative exact MOF code match earns "low" risk
    assert result.risk_level != RISK_LOW


def test_unparseable_closing_date_treated_as_unknown():
    match = _match(closing_date="not a real date")
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)

    assert result.days_remaining is None
    assert result.factor_scores["submission_urgency"] == 50


def test_competition_level_is_always_neutral_and_honestly_noted():
    match = _match(match_type=MATCH_TYPE_EXACT_MOF_CODE, score=100)
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)

    assert result.factor_scores["competition_level"] == 50
    assert "not available" in result.competitors_note.lower()
    assert "collected yet" in result.competitors_note.lower()


def test_estimated_value_extracted_from_title_when_stated():
    match = _match(title="Tender for Event Management - Anggaran RM 250,000.00")
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)
    assert result.estimated_value is not None
    assert "250,000" in result.estimated_value


def test_estimated_value_none_when_not_stated():
    match = _match(title="Tender for Event Management")
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)
    assert result.estimated_value is None
    assert result.factor_scores["tender_size"] == 50  # neutral, not penalized


def test_large_estimated_value_scores_higher_tender_size_than_small():
    small = _match(title="Tender for Event - RM 5,000")
    large = _match(title="Tender for Event - RM 800,000")

    small_result = score_opportunity(small, [], {}, NO_PREFERENCES, today=TODAY)
    large_result = score_opportunity(large, [], {}, NO_PREFERENCES, today=TODAY)

    assert large_result.factor_scores["tender_size"] > small_result.factor_scores["tender_size"]


def test_positive_reasons_and_negative_risks_are_never_empty():
    strong = _match(
        title="Penganjuran Persidangan dan Pameran", match_type=MATCH_TYPE_EXACT_MOF_CODE, score=100
    )
    weak = _match(title="Sample tender", match_type=MATCH_TYPE_KEYWORD, score=40)

    for match in (strong, weak):
        result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)
        assert len(result.positive_reasons) >= 1
        assert len(result.negative_risks) >= 1


def test_negative_keyword_present_on_exact_match_lowers_scope_understanding():
    clean = _match(
        title="Penganjuran Majlis Rasmi Kerajaan", match_type=MATCH_TYPE_EXACT_MOF_CODE, score=100
    )
    with_negative = _match(
        title="Penganjuran Majlis dan Perkhidmatan Pembersihan",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
    )

    clean_result = score_opportunity(clean, [], {}, NO_PREFERENCES, today=TODAY)
    negative_result = score_opportunity(with_negative, [], {}, NO_PREFERENCES, today=TODAY)

    assert (
        negative_result.factor_scores["scope_understanding"]
        < clean_result.factor_scores["scope_understanding"]
    )
    assert any("pembersihan" in risk.lower() for risk in negative_result.negative_risks)
