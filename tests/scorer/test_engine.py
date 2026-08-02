from dataclasses import replace
from datetime import date

from fais_agent.matcher.models import (
    MATCH_TYPE_EXACT_MOF_CODE,
    MATCH_TYPE_KEYWORD,
    MATCH_TYPE_NO_MATCH,
    TenderMatch,
)
from fais_agent.scorer.config import AgencyPreferences, load_scoring_context
from fais_agent.scorer.engine import (
    EXACT_MOF_MATCH_SCORE_FLOOR,
    _category_fit_score,
    score_opportunity,
)
from fais_agent.scorer.models import RISK_HIGH, RISK_LOW

TODAY = date(2026, 7, 8)

# Loads the REAL config (capability_concept_map.yaml, event_taxonomy.yaml,
# negative_keywords.yaml, procurement_intent_patterns.yaml,
# competitor_intelligence.yaml) so these tests exercise the same data the
# production pipeline does - history/agency_preferences are pinned to
# empty here regardless of what's on disk, for deterministic per-test
# control via dataclasses.replace().
_REAL_CONTEXT = load_scoring_context()
NO_PREFERENCES = AgencyPreferences(preferred_agencies=[], avoid_agencies=[])
DEFAULT_CONTEXT = replace(_REAL_CONTEXT, agency_preferences=NO_PREFERENCES, history=[])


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
        matched_mof_codes=[],
    )
    defaults.update(overrides)
    return TenderMatch(**defaults)


def test_exact_match_with_all_signals_aligned_scores_five_stars():
    # Every factor pulling the same direction: exact code match, a title
    # with real procurement-intent phrasing and several event-taxonomy
    # categories, ideal category, preferred agency, comfortable window.
    context = replace(
        DEFAULT_CONTEXT,
        agency_preferences=AgencyPreferences(preferred_agencies=["GOOD AGENCY"], avoid_agencies=[]),
    )
    match = _match(
        title=(
            "Perkhidmatan Mengurus Majlis Rasmi, Pameran dan Persidangan Kebangsaan "
            "Termasuk Audio Visual dan Fotografi"
        ),
        agency="Good Agency",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        matched_mof_code="221305",
        matched_mof_codes=["221305"],
        category="Perkhidmatan",
        closing_date="20/07/2026",  # 12 days from TODAY - ideal window
    )
    result = score_opportunity(match, context, today=TODAY)

    assert result.opportunity_score >= 85
    assert result.star_rating == "★★★★★"
    assert result.tier_label == "MUST BID"
    assert result.risk_level == RISK_LOW
    assert result.days_remaining == 12
    assert "MUST BID" in result.recommended_action
    assert str(result.opportunity_score) in result.score_reason
    assert result.factor_scores["agency_behaviour"] == 100


def test_exact_mof_match_never_scores_below_the_floor():
    # "Always use MOF codes as highest priority" - an exact MOF code match
    # is the government portal itself confirming the category fit, so it
    # must never be diluted below EXACT_MOF_MATCH_SCORE_FLOOR by weaker
    # secondary factors (e.g. a generic/Malay-language title with no
    # capability/event/procurement-intent signal at all).
    context = replace(DEFAULT_CONTEXT, capabilities=[])
    match = _match(
        title="Perkhidmatan Am Bagi Sekolah",
        agency="Unknown Agency",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        matched_mof_code="221305",
        matched_mof_codes=["221305"],
        category=None,
        closing_date=None,
    )
    result = score_opportunity(match, context, today=TODAY)

    assert result.opportunity_score >= EXACT_MOF_MATCH_SCORE_FLOOR
    assert result.tier_label in ("HIGH PRIORITY", "MUST BID")


def test_no_match_scores_low_and_ignore_tier():
    match = _match(title="COMPLETELY UNRELATED PROCUREMENT", match_type=MATCH_TYPE_NO_MATCH, score=0)
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)

    assert result.star_rating == "★☆☆☆☆"
    assert result.tier_label == "IGNORE"
    assert "IGNORE" in result.recommended_action


def test_already_closed_tender_flagged_and_not_recommended():
    match = _match(
        title="STAGE SETUP TENDER",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        matched_mof_codes=["221305"],
        closing_date="01/07/2026",  # 7 days AGO relative to TODAY
    )
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)

    assert result.days_remaining == -7
    # submission_complexity is where urgency now lives (folded in, not a
    # separate factor) - an already-closed tender is forced to 0.
    assert result.factor_scores["submission_complexity"] == 0
    assert "already passed" in result.recommended_action


def test_very_urgent_closing_date_flagged_high_risk_and_urgent_action():
    match = _match(
        title="STAGE SETUP TENDER",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        matched_mof_codes=["221305"],
        closing_date="09/07/2026",  # 1 day from TODAY
    )
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)

    assert result.risk_level == RISK_HIGH
    assert "Urgent" in result.recommended_action
    assert result.factor_scores["submission_complexity"] <= 20


def test_category_fit_perkhidmatan_scores_higher_than_kerja():
    # category_fit is no longer a separately-weighted factor (folded into
    # submission_complexity/estimated_profitability/positive_reasons
    # instead), but the underlying classification is still used directly.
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
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)
    assert any("Perkhidmatan" in reason for reason in result.positive_reasons)


def test_capability_match_scores_higher_with_matching_title():
    relevant = _match(title="TENDER FOR STAGE SETUP AND AUDIO VISUAL SERVICES")
    irrelevant = _match(title="TENDER FOR MEDICAL SUPPLIES")

    relevant_result = score_opportunity(relevant, DEFAULT_CONTEXT, today=TODAY)
    irrelevant_result = score_opportunity(irrelevant, DEFAULT_CONTEXT, today=TODAY)

    assert (
        relevant_result.factor_scores["capability_match"]
        > irrelevant_result.factor_scores["capability_match"]
    )


def test_preferred_agency_scores_higher_than_avoided_agency():
    context = replace(
        DEFAULT_CONTEXT,
        agency_preferences=AgencyPreferences(
            preferred_agencies=["MINISTRY OF GOOD PAYERS"], avoid_agencies=["MINISTRY OF SLOW PAYERS"]
        ),
    )
    preferred = _match(agency="Ministry of Good Payers")
    avoided = _match(agency="Ministry of Slow Payers")

    preferred_result = score_opportunity(preferred, context, today=TODAY)
    avoided_result = score_opportunity(avoided, context, today=TODAY)

    assert preferred_result.factor_scores["agency_behaviour"] == 100
    assert avoided_result.factor_scores["agency_behaviour"] == 0


def test_agency_behaviour_is_neutral_when_no_preference_or_history_recorded():
    match = _match(agency="Some Unrecorded Agency")
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)
    assert result.factor_scores["agency_behaviour"] == 50
    assert "insufficient historical data" in result.agency_intelligence_note.lower()


def test_keyword_match_type_is_never_low_risk():
    match = _match(
        title="STAGE SETUP TENDER",
        match_type=MATCH_TYPE_KEYWORD,
        score=55,
        matched_mof_code="221305",
        matched_mof_codes=["221305"],
        closing_date="30/07/2026",  # plenty of time
    )
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)

    # only an authoritative exact MOF code match earns "low" risk
    assert result.risk_level != RISK_LOW


def test_unparseable_closing_date_leaves_submission_complexity_at_category_proxy():
    match = _match(closing_date="not a real date")
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)

    assert result.days_remaining is None
    # No urgency cap applies (unknown deadline), and with no requirement
    # keywords/category/value signal, the proxy is neutral.
    assert result.factor_scores["submission_complexity"] == 50


def test_estimated_competition_is_honestly_neutral_with_no_data():
    match = _match(match_type=MATCH_TYPE_EXACT_MOF_CODE, score=100, matched_mof_codes=["221305"])
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)

    assert result.factor_scores["estimated_competition"] == 50
    assert "not available" in result.competitors_note.lower()


def test_estimated_value_extracted_from_title_when_stated():
    match = _match(title="Tender for Event Management - Anggaran RM 250,000.00")
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)
    assert result.estimated_value is not None
    assert "250,000" in result.estimated_value
    assert result.estimated_value_numeric == 250000.0


def test_estimated_value_none_when_not_stated():
    match = _match(title="Tender for Event Management")
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)
    assert result.estimated_value is None
    assert result.estimated_value_numeric is None
    assert "not stated" in result.profitability_note.lower()


def test_estimated_value_range_takes_upper_bound():
    match = _match(title="Tender for Event Management - RM50,000 hingga RM80,000")
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)
    assert result.estimated_value_numeric == 80000.0


def test_large_estimated_value_scores_higher_profitability_than_small():
    small = _match(title="Tender for Event - RM 5,000")
    large = _match(title="Tender for Event - RM 800,000")

    small_result = score_opportunity(small, DEFAULT_CONTEXT, today=TODAY)
    large_result = score_opportunity(large, DEFAULT_CONTEXT, today=TODAY)

    assert (
        large_result.factor_scores["estimated_profitability"]
        > small_result.factor_scores["estimated_profitability"]
    )


def test_positive_reasons_and_negative_risks_are_never_empty():
    strong = _match(
        title="Penganjuran Persidangan dan Pameran", match_type=MATCH_TYPE_EXACT_MOF_CODE, score=100,
        matched_mof_codes=["221305"],
    )
    weak = _match(title="Sample tender", match_type=MATCH_TYPE_KEYWORD, score=40, matched_mof_codes=["221305"])

    for match in (strong, weak):
        result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)
        assert len(result.positive_reasons) >= 1
        assert len(result.negative_risks) >= 1


def test_negative_keyword_present_on_exact_match_lowers_event_industry_match():
    clean = _match(
        title="Penganjuran Majlis Rasmi Kerajaan", match_type=MATCH_TYPE_EXACT_MOF_CODE, score=100,
        matched_mof_codes=["221305"],
    )
    with_negative = _match(
        title="Penganjuran Majlis dan Perkhidmatan Pembersihan",
        match_type=MATCH_TYPE_EXACT_MOF_CODE,
        score=100,
        matched_mof_codes=["221305"],
    )

    clean_result = score_opportunity(clean, DEFAULT_CONTEXT, today=TODAY)
    negative_result = score_opportunity(with_negative, DEFAULT_CONTEXT, today=TODAY)

    assert (
        negative_result.factor_scores["event_industry_match"]
        < clean_result.factor_scores["event_industry_match"]
    )
    assert any("pembersihan" in risk.lower() for risk in negative_result.negative_risks)


def test_procurement_intent_phrase_scores_higher_than_bare_noun():
    phrase = _match(title="Perkhidmatan Mengurus Majlis Rasmi Kerajaan")
    bare_noun = _match(title="Majlis Rasmi Kerajaan")

    phrase_result = score_opportunity(phrase, DEFAULT_CONTEXT, today=TODAY)
    bare_result = score_opportunity(bare_noun, DEFAULT_CONTEXT, today=TODAY)

    assert (
        phrase_result.factor_scores["procurement_intent"]
        > bare_result.factor_scores["procurement_intent"]
    )


def test_proposal_readiness_reflects_knowledge_base(tmp_path):
    from fais_agent.knowledge.service import load_knowledge_base

    knowledge_dir = tmp_path / "knowledge"
    cidb_dir = knowledge_dir / "certificates" / "cidb"
    cidb_dir.mkdir(parents=True)
    (cidb_dir / "cidb_cert.pdf").write_text("fake", encoding="utf-8")

    context = replace(DEFAULT_CONTEXT, knowledge_base=load_knowledge_base(knowledge_dir))
    match = _match(title="Tender requiring CIDB registration and certification")
    result = score_opportunity(match, context, today=TODAY)

    assert result.readiness.cidb_ready is True
    assert result.factor_scores["proposal_readiness"] == 100


def test_checklist_winning_probability_matches_final_opportunity_score():
    match = _match(match_type=MATCH_TYPE_EXACT_MOF_CODE, score=100, matched_mof_codes=["221305"])
    result = score_opportunity(match, DEFAULT_CONTEXT, today=TODAY)
    assert result.checklist.winning_probability == result.opportunity_score
