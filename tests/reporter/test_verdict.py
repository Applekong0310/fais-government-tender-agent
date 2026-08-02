from fais_agent.manual_review.models import (
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)
from fais_agent.reporter.verdict import (
    DECISION_MAYBE,
    DECISION_NO,
    DECISION_YES,
    build_business_verdict,
)
from fais_agent.scorer.models import RISK_HIGH, RISK_LOW, OpportunityScore


def _checklist(**overrides):
    defaults = dict(
        budget=None,
        needs_cidb=False,
        needs_iso=False,
        needs_presentation=False,
        needs_company_profile=False,
        needs_bank_guarantee=False,
        needs_past_experience=False,
        needs_technical_proposal=False,
        winning_probability=80,
        summary="No requirements detected yet.",
    )
    defaults.update(overrides)
    return RequirementsChecklist(**defaults)


def _readiness(**overrides):
    defaults = dict(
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
    defaults.update(overrides)
    return TenderReadiness(**defaults)


def _score(**overrides):
    defaults = dict(
        source_id="myprocurement",
        tender_ref="myprocurement:1",
        title="Sample Tender",
        agency="Sample Agency",
        match_type="exact_mof_code",
        matched_mof_code="221305",
        matched_mof_codes=["221305"],
        matched_mof_description="Stage / exhibition / carnival / event setup",
        match_reason="Exact MOF code match: 221305.",
        category="Perkhidmatan",
        closing_date="20/07/2026",
        days_remaining=12,
        detail_url=None,
        factor_scores={"exact_mof_match": 100, "estimated_profitability": 70},
        opportunity_score=80,
        star_rating="★★★★☆",
        tier_label="HIGH PRIORITY",
        risk_level=RISK_LOW,
        recommended_action="HIGH PRIORITY - strong fit. Prepare a competitive bid.",
        score_reason="Overall opportunity score 80/100.",
        estimated_value=None,
        estimated_value_numeric=None,
        positive_reasons=["Exact MOF code match (221305) - officially confirmed scope fit."],
        negative_risks=["Limited historical data for this agency yet."],
        competitors_note="Not available - no competitor intelligence data has been collected yet.",
        agency_intelligence_note="Insufficient historical data yet (0 observations).",
        historical_pattern_note="Insufficient historical data yet (0 similar tenders found).",
        profitability_note="Tender value not stated - estimated qualitatively.",
        checklist=_checklist(),
        readiness=_readiness(),
    )
    defaults.update(overrides)
    return OpportunityScore(**defaults)


def _manual_review_dossier(**overrides):
    defaults = dict(
        source_id="eperolehan",
        tender_ref="eperolehan:abc",
        title="Manual review tender",
        agency="Sample Agency",
        detail_url=None,
        why_manual_review="Requires manual check.",
        predicted_match_probability=40,
        predicted_mof_codes=[
            PredictedMofCode(code="221305", description="Stage setup", keyword_hits=["stage"])
        ],
        predicted_capabilities=["Stage setup"],
        download_instructions="Go to the source website and search for this tender.",
        checklist=_checklist(winning_probability=55),
        readiness=_readiness(overall_ready=False, readiness_percentage=40, gaps=["CIDB missing."]),
    )
    defaults.update(overrides)
    return ManualReviewDossier(**defaults)


def test_strong_top_opportunity_is_yes():
    strong = _score(opportunity_score=90, tier_label="MUST BID", risk_level=RISK_LOW)
    verdict = build_business_verdict([strong], [])

    assert verdict.decision == DECISION_YES
    assert "Sample Tender" in verdict.why
    assert verdict.commercial_opportunity
    assert verdict.commercial_risk
    assert verdict.operational_risk
    assert verdict.preparation_effort
    assert verdict.estimated_roi


def test_strong_score_but_high_risk_is_maybe_not_yes():
    # A high-scoring tender that's nonetheless flagged high risk (e.g.
    # closing in under 3 days) deserves a considered MAYBE, not a blind YES.
    risky = _score(opportunity_score=90, tier_label="MUST BID", risk_level=RISK_HIGH)
    verdict = build_business_verdict([risky], [])

    assert verdict.decision == DECISION_MAYBE


def test_mid_score_is_maybe():
    mid = _score(opportunity_score=55, tier_label="REVIEW")
    verdict = build_business_verdict([mid], [])

    assert verdict.decision == DECISION_MAYBE


def test_weak_score_is_no():
    weak = _score(opportunity_score=25, tier_label="IGNORE", match_type="keyword")
    verdict = build_business_verdict([weak], [])

    assert verdict.decision == DECISION_NO


def test_no_scores_but_manual_review_lead_is_maybe_not_no():
    dossier = _manual_review_dossier()
    verdict = build_business_verdict([], [dossier])

    assert verdict.decision == DECISION_MAYBE
    assert "Manual review tender" in verdict.why
    assert "hasn't been reviewed yet" in verdict.why


def test_nothing_at_all_is_no():
    verdict = build_business_verdict([], [])

    assert verdict.decision == DECISION_NO
    assert "No relevant opportunities" in verdict.why
    assert verdict.commercial_opportunity == "None today."


def test_all_seven_fields_always_populated():
    for scores, dossiers in (
        ([_score()], []),
        ([], [_manual_review_dossier()]),
        ([], []),
    ):
        verdict = build_business_verdict(scores, dossiers)
        assert verdict.decision in (DECISION_YES, DECISION_NO, DECISION_MAYBE)
        for field in (
            verdict.why,
            verdict.commercial_opportunity,
            verdict.commercial_risk,
            verdict.operational_risk,
            verdict.preparation_effort,
            verdict.estimated_roi,
        ):
            assert field
