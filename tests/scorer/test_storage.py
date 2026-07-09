from fais_agent.scorer import storage
from fais_agent.scorer.models import OpportunityScore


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
        tier_label="Must Bid",
        risk_level="low",
        recommended_action="Must Bid - strong win probability. Prepare and submit a bid as a priority.",
        score_reason="Overall opportunity score 90/100.",
        estimated_value=None,
        positive_reasons=["Exact MOF code match (221305) - officially confirmed scope fit."],
        negative_risks=["No historical agency win-rate or competitor intelligence data available yet."],
        competitors_note="Not available - no competitor intelligence data has been collected yet.",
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
