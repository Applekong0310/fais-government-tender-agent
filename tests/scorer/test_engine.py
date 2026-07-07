from datetime import date

from fais_agent.matcher.models import (
    MATCH_TYPE_EXACT_MOF_CODE,
    MATCH_TYPE_KEYWORD,
    MATCH_TYPE_NO_MATCH,
    TenderMatch,
)
from fais_agent.profile.models import Capability
from fais_agent.scorer.config import AgencyPreferences
from fais_agent.scorer.engine import score_opportunity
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
    # multiple capabilities/keywords, ideal category, preferred agency,
    # comfortable closing window.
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
    assert result.risk_level == RISK_LOW
    assert result.days_remaining == 12
    assert "Strongly recommended" in result.recommended_action
    assert str(result.opportunity_score) in result.score_reason


def test_exact_match_with_only_generic_signals_scores_four_stars():
    # Exact code match plus good category/timing, but a generic title and
    # unknown agency - a real, confirmed match that still isn't a "perfect"
    # opportunity on paper, so it should land just below five stars.
    match = _match(
        title="TENDER FOR STAGE SETUP SERVICES",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        matched_mof_code="221305",
        category="Perkhidmatan",
        closing_date="20/07/2026",
    )
    result = score_opportunity(match, CAPABILITIES, KEYWORD_MAP, NO_PREFERENCES, today=TODAY)

    assert 65 <= result.opportunity_score < 85
    assert result.star_rating == "★★★★☆"
    assert result.risk_level == RISK_LOW


def test_no_match_scores_low_and_one_star():
    match = _match(title="COMPLETELY UNRELATED PROCUREMENT", match_type=MATCH_TYPE_NO_MATCH, score=0)
    result = score_opportunity(match, CAPABILITIES, KEYWORD_MAP, NO_PREFERENCES, today=TODAY)

    assert result.star_rating == "★☆☆☆☆"
    assert "Not recommended" in result.recommended_action


def test_already_closed_tender_flagged_and_not_recommended():
    match = _match(
        title="STAGE SETUP TENDER",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        closing_date="01/07/2026",  # 7 days AGO relative to TODAY
    )
    result = score_opportunity(match, CAPABILITIES, KEYWORD_MAP, NO_PREFERENCES, today=TODAY)

    assert result.days_remaining == -7
    assert result.factor_scores["closing_date_urgency"] == 0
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
    services = _match(category="Perkhidmatan")
    works = _match(category="Kerja")

    services_result = score_opportunity(services, [], {}, NO_PREFERENCES, today=TODAY)
    works_result = score_opportunity(works, [], {}, NO_PREFERENCES, today=TODAY)

    assert services_result.factor_scores["category_fit"] > works_result.factor_scores["category_fit"]


def test_category_fit_matches_compound_real_world_category_values():
    # Real MyProcurement data uses compound category names, e.g.
    # "Perkhidmatan Bukan Perunding" (Non-Consulting Services), not just
    # the plain root word "Perkhidmatan".
    match = _match(category="Perkhidmatan Bukan Perunding")
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)
    assert result.factor_scores["category_fit"] == 100


def test_unknown_category_is_neutral():
    match = _match(category=None)
    result = score_opportunity(match, [], {}, NO_PREFERENCES, today=TODAY)
    assert result.factor_scores["category_fit"] == 50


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

    assert preferred_result.factor_scores["agency_signal"] == 100
    assert avoided_result.factor_scores["agency_signal"] == 0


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
    assert result.factor_scores["closing_date_urgency"] == 50
