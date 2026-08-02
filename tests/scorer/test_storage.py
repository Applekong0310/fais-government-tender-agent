from fais_agent.manual_review.models import RequirementsChecklist, TenderReadiness
from fais_agent.scorer import storage
from fais_agent.scorer.models import OpportunityScore


def _checklist(winning_probability=90):
    return RequirementsChecklist(
        budget=None,
        needs_cidb=False,
        needs_iso=False,
        needs_presentation=False,
        needs_company_profile=False,
        needs_bank_guarantee=False,
        needs_past_experience=False,
        needs_technical_proposal=False,
        winning_probability=winning_probability,
        summary="No requirements detected yet.",
    )


def _readiness():
    return TenderReadiness(
        cidb_ready=True,
        cidb_evidence=[],
        iso_ready=True,
        iso_evidence=[],
        bank_guarantee_ready=True,
        financial_evidence=[],
        past_experience_ready=True,
        past_experience_evidence=[],
        company_profile_ready=True,
        company_profile_evidence=[],
        overall_ready=True,
        readiness_percentage=100,
        gaps=[],
        reminders=[],
    )


def _score(tender_ref="test:1", opportunity_score=90):
    return OpportunityScore(
        source_id="test",
        tender_ref=tender_ref,
        title="Sample tender",
        agency="Sample Agency",
        match_type="exact_mof_code",
        matched_mof_code="221305",
        matched_mof_codes=["221305"],
        matched_mof_description="Stage / exhibition / carnival / event setup",
        match_reason="Exact MOF code match: 221305 (Stage / exhibition / carnival / event setup).",
        category="Perkhidmatan",
        closing_date="20/07/2026",
        days_remaining=12,
        detail_url=None,
        factor_scores={"exact_mof_match": 100},
        opportunity_score=opportunity_score,
        star_rating="★★★★★",
        tier_label="MUST BID",
        risk_level="low",
        recommended_action="MUST BID - strong win probability. Prepare and submit a bid as a priority.",
        score_reason="Overall opportunity score 90/100.",
        estimated_value=None,
        estimated_value_numeric=None,
        positive_reasons=["Exact MOF code match (221305) - officially confirmed scope fit."],
        negative_risks=["Limited historical data for this agency yet."],
        competitors_note="Not available - no competitor intelligence data has been collected yet.",
        agency_intelligence_note="Insufficient historical data yet (0 observations).",
        historical_pattern_note="Insufficient historical data yet (0 similar tenders found).",
        profitability_note="Tender value not stated - estimated qualitatively.",
        checklist=_checklist(opportunity_score),
        readiness=_readiness(),
    )


def test_load_scores_returns_empty_list_when_no_file(tmp_path):
    assert storage.load_scores(tmp_path / "scored_opportunities.json") == []


def test_save_and_load_round_trip(tmp_path):
    output_path = tmp_path / "scored_opportunities.json"
    scores = [_score("a", 90), _score("b", 55)]

    storage.save_scores(scores, output_path)
    loaded = storage.load_scores(output_path)

    assert loaded == scores


def test_save_creates_parent_directories(tmp_path):
    output_path = tmp_path / "nested" / "dir" / "scored_opportunities.json"
    storage.save_scores([_score()], output_path)
    assert output_path.exists()
