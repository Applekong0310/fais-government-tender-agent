from datetime import date

from fais_agent.manual_review.models import (
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)
from fais_agent.reporter.engine import render_report
from fais_agent.scorer.models import OpportunityScore

TODAY = date(2026, 7, 8)


def _checklist(**overrides):
    defaults = dict(
        budget="RM 50,000.00",
        needs_cidb=True,
        needs_iso=False,
        needs_presentation=False,
        needs_company_profile=True,
        needs_bank_guarantee=False,
        needs_past_experience=False,
        needs_technical_proposal=False,
        winning_probability=40,
        summary="Detected requirement(s): CIDB registration, Company profile.",
    )
    defaults.update(overrides)
    return RequirementsChecklist(**defaults)


def _readiness(**overrides):
    defaults = dict(
        cidb_ready=False,
        cidb_evidence=[],
        iso_ready=True,
        iso_evidence=[],
        bank_guarantee_ready=True,
        financial_evidence=[],
        past_experience_ready=True,
        past_experience_evidence=[],
        company_profile_ready=True,
        company_profile_evidence=["company_profile_2026.pdf"],
        overall_ready=False,
        readiness_percentage=80,
        gaps=["CIDB certificate required, but none found in knowledge/certificates/cidb/."],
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
        match_reason="Exact MOF code match: 221305 (Stage / exhibition / carnival / event setup).",
        category="Perkhidmatan",
        closing_date="15/07/2026",
        days_remaining=7,
        detail_url="https://example.com/tender/1",
        factor_scores={"exact_mof_match": 100, "estimated_profitability": 70},
        opportunity_score=90,
        star_rating="★★★★★",
        tier_label="MUST BID",
        risk_level="low",
        recommended_action="MUST BID - strong win probability. Prepare and submit a bid as a priority.",
        score_reason="Overall opportunity score 90/100 - exact MOF match 100/100 (20% weight).",
        estimated_value=None,
        estimated_value_numeric=None,
        positive_reasons=["Exact MOF code match (221305) - officially confirmed scope fit."],
        negative_risks=["Limited historical data for this agency yet."],
        competitors_note="Not available - no competitor intelligence data has been collected yet.",
        agency_intelligence_note="Insufficient historical data yet (0 observations).",
        historical_pattern_note="Insufficient historical data yet (0 similar tenders found).",
        profitability_note="Tender value not stated - estimated qualitatively.",
        checklist=_checklist(),
        readiness=_readiness(overall_ready=True, readiness_percentage=100, gaps=[]),
    )
    defaults.update(overrides)
    return OpportunityScore(**defaults)


def _manual_review_dossier(**overrides):
    defaults = dict(
        source_id="eperolehan",
        tender_ref="eperolehan:abc",
        title="Manual review tender",
        agency="Sample Agency",
        detail_url="https://www.eperolehan.gov.my/quotation-tender-notice",
        why_manual_review="Requires manual check.",
        predicted_match_probability=40,
        predicted_mof_codes=[
            PredictedMofCode(code="221305", description="Stage setup", keyword_hits=["stage"])
        ],
        predicted_capabilities=["Stage setup"],
        download_instructions="Go to the ePerolehan notice board and search for this tender.",
        checklist=_checklist(),
        readiness=_readiness(),
    )
    defaults.update(overrides)
    return ManualReviewDossier(**defaults)


def test_render_report_with_no_matches():
    report = render_report(TODAY, total_scanned=50, scores=[], manual_review_dossiers=[])

    assert "# Executive Summary" in report
    assert "**Total tenders scanned:** 50" in report
    assert "**Total matched:** 0" in report
    assert "No matching tenders were found today" in report


def test_render_report_all_sections_present():
    high = _score()
    medium = _score(
        tender_ref="myprocurement:2", title="Medium tender", opportunity_score=50, star_rating="★★★☆☆"
    )
    low = _score(
        tender_ref="myprocurement:3", title="Low tender", opportunity_score=20, star_rating="★☆☆☆☆"
    )

    report = render_report(
        TODAY,
        total_scanned=100,
        scores=[high, medium, low],
        manual_review_dossiers=[_manual_review_dossier()],
    )

    for heading in [
        "# Executive Summary",
        "# Executive Verdict",
        "# What To Do Today",
        "# Top Opportunities",
        "# Medium Opportunities",
        "# Low Opportunities",
        "# Closing Soon",
        "# Manual Review Required",
    ]:
        assert heading in report

    assert "Sample Tender" in report
    assert "Medium tender" in report
    assert "Low tender" in report
    assert "Manual review tender" in report


def test_manual_review_block_includes_all_required_fields():
    dossier = _manual_review_dossier()
    report = render_report(TODAY, total_scanned=5, scores=[], manual_review_dossiers=[dossier])

    manual_section = report.split("# Manual Review Required")[1]
    assert "**Government Agency:** Sample Agency" in manual_section
    assert "**Why it is still worth reviewing:** Requires manual check." in manual_section
    assert "**Predicted MOF code(s):** 221305 (Stage setup) - matched on: stage" in manual_section
    assert "**Predicted required capabilities:** Stage setup" in manual_section
    assert "**Estimated confidence:** 40%" in manual_section
    assert "**Budget:** RM 50,000.00" in manual_section
    assert "CIDB: Yes" in manual_section
    assert "ISO: No" in manual_section
    assert "**Winning Probability:** 40%" in manual_section
    assert "**Checklist notes:** Detected requirement(s): CIDB registration" in manual_section
    assert "**Readiness (knowledge/ documents on file):** Missing document(s) (80%)" in manual_section
    assert "CIDB: Missing" in manual_section
    assert "**Gaps:** CIDB certificate required" in manual_section
    assert "**What to manually download:** Go to the ePerolehan notice board" in manual_section
    assert "analyze_uploaded_pdf" in manual_section
    assert "eperolehan:abc" in manual_section


def test_executive_summary_counts_are_correct():
    high = _score()
    medium = _score(tender_ref="b", opportunity_score=50, star_rating="★★★☆☆")
    report = render_report(
        TODAY,
        total_scanned=42,
        scores=[high, medium],
        manual_review_dossiers=[_manual_review_dossier()],
    )

    assert "**Total tenders scanned:** 42" in report
    assert "**Total matched:** 2" in report
    assert "**Total high-priority opportunities:** 1" in report
    assert "**Total manual review items:** 1" in report


def test_top_opportunity_block_includes_all_required_fields():
    score = _score()
    report = render_report(TODAY, total_scanned=10, scores=[score], manual_review_dossiers=[])

    assert "**Government Agency:** Sample Agency" in report
    assert "**Website:** myprocurement" in report
    assert "**Closing Date:**" in report
    assert "**Estimated Value:** Not stated" in report
    assert "**Winning Probability:** 90% (★★★★★ MUST BID)" in report
    assert "**Score Breakdown:**" in report
    assert "**Matching MOF Code(s):** 221305" in report
    assert "**Why it matched:** Exact MOF code match" in report
    assert "**Positive Reasons:**" in report
    assert "**Negative Risks:**" in report
    assert "**Competitors likely to bid:**" in report
    assert "**Agency Intelligence:**" in report
    assert "**Similar Historical Tenders:**" in report
    assert "**Profitability Estimate:**" in report
    assert "**Proposal Readiness:** Ready (100%)" in report
    assert "**Risk Level:** Low" in report
    assert "**Recommended Action:** MUST BID" in report


def test_closing_soon_includes_only_tenders_within_seven_days():
    soon = _score(tender_ref="a", days_remaining=3, closing_date="11/07/2026")
    far = _score(
        tender_ref="b",
        title="Far tender",
        days_remaining=30,
        closing_date="07/08/2026",
        opportunity_score=40,
        star_rating="★★☆☆☆",
    )

    report = render_report(TODAY, total_scanned=5, scores=[soon, far], manual_review_dossiers=[])

    closing_soon_section = report.split("# Closing Soon")[1].split("# Manual Review Required")[0]
    assert "Sample Tender" in closing_soon_section
    assert "Far tender" not in closing_soon_section


def test_already_closed_tender_excluded_from_closing_soon():
    closed = _score(days_remaining=-2, closing_date="01/07/2026")
    report = render_report(TODAY, total_scanned=5, scores=[closed], manual_review_dossiers=[])

    closing_soon_section = report.split("# Closing Soon")[1].split("# Manual Review Required")[0]
    assert "No opportunities are closing within" in closing_soon_section


def test_what_to_do_today_mentions_urgent_and_manual_review_counts():
    urgent = _score(days_remaining=2, closing_date="10/07/2026")
    report = render_report(
        TODAY,
        total_scanned=5,
        scores=[urgent],
        manual_review_dossiers=[
            _manual_review_dossier(),
            _manual_review_dossier(tender_ref="eperolehan:def"),
        ],
    )

    section = report.split("# What To Do Today")[1].split("# Top Opportunities")[0]
    assert "tender(s) close within 7 days" in section
    assert "2 tender document(s) require manual review" in section


def test_what_to_do_today_lists_low_priority_as_ignorable():
    low = _score(opportunity_score=20, star_rating="★☆☆☆☆", days_remaining=30)
    report = render_report(TODAY, total_scanned=5, scores=[low], manual_review_dossiers=[])

    section = report.split("# What To Do Today")[1].split("# Top Opportunities")[0]
    assert "**What should we ignore?**" in section
    assert "Sample Tender" in section


def test_what_to_do_today_flags_readiness_gap_as_something_to_prepare():
    not_ready = _score(readiness=_readiness())  # overall_ready=False by default
    report = render_report(TODAY, total_scanned=5, scores=[not_ready], manual_review_dossiers=[])

    section = report.split("# What To Do Today")[1].split("# Top Opportunities")[0]
    assert "**What should we prepare?**" in section
    assert "proposal-readiness gap" in section


def test_what_to_do_today_answers_all_four_fixed_questions():
    report = render_report(TODAY, total_scanned=5, scores=[_score()], manual_review_dossiers=[])
    section = report.split("# What To Do Today")[1].split("# Top Opportunities")[0]

    assert "**What should we bid today?**" in section
    assert "**What should we ignore?**" in section
    assert "**What should we prepare?**" in section
    assert "**What is today's biggest opportunity?**" in section


def test_executive_verdict_says_yes_for_a_strong_top_opportunity():
    strong = _score(opportunity_score=90, tier_label="MUST BID", risk_level="low")
    report = render_report(TODAY, total_scanned=5, scores=[strong], manual_review_dossiers=[])

    verdict_section = report.split("# Executive Verdict")[1].split("# What To Do Today")[0]
    assert "**Would I bid?** YES" in verdict_section
    assert "**Why?**" in verdict_section
    assert "**Commercial opportunity:**" in verdict_section
    assert "**Commercial risk:**" in verdict_section
    assert "**Operational risk:**" in verdict_section
    assert "**Preparation effort:**" in verdict_section
    assert "**Estimated ROI:**" in verdict_section


def test_executive_verdict_says_no_for_a_weak_top_opportunity():
    weak = _score(opportunity_score=35, tier_label="IGNORE", match_type="keyword")
    report = render_report(TODAY, total_scanned=5, scores=[weak], manual_review_dossiers=[])

    verdict_section = report.split("# Executive Verdict")[1].split("# What To Do Today")[0]
    assert "**Would I bid?** NO" in verdict_section


def test_executive_verdict_falls_back_to_manual_review_when_no_matches():
    dossier = _manual_review_dossier(checklist=_checklist(winning_probability=55))
    report = render_report(TODAY, total_scanned=5, scores=[], manual_review_dossiers=[dossier])

    verdict_section = report.split("# Executive Verdict")[1].split("# What To Do Today")[0]
    assert "Manual review tender" in verdict_section
    assert "hasn't been reviewed yet" in verdict_section


def test_executive_verdict_says_no_when_nothing_found_at_all():
    report = render_report(TODAY, total_scanned=5, scores=[], manual_review_dossiers=[])

    verdict_section = report.split("# Executive Verdict")[1].split("# What To Do Today")[0]
    assert "**Would I bid?** NO" in verdict_section
    assert "No relevant opportunities were found today." in verdict_section
