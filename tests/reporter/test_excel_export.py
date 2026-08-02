from openpyxl import load_workbook

from fais_agent.manual_review.models import (
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)
from fais_agent.reporter.excel_export import render_report_to_excel
from fais_agent.scorer.models import OpportunityScore


def _score(**overrides):
    defaults = dict(
        source_id="myprocurement",
        tender_ref="myprocurement:1",
        title="Sample Tender",
        agency="Sample Agency",
        match_type="exact_mof_code",
        matched_mof_code="221305",
        matched_mof_codes=["221305"],
        matched_mof_description="Stage setup",
        match_reason="Exact MOF code match: 221305.",
        category="Perkhidmatan",
        closing_date="15/07/2026",
        days_remaining=6,
        detail_url="https://example.com/tender/1",
        factor_scores={"exact_mof_match": 100, "estimated_profitability": 70},
        opportunity_score=90,
        star_rating="★★★★★",
        tier_label="MUST BID",
        risk_level="low",
        recommended_action="MUST BID - strong win probability. Prepare and submit a bid as a priority.",
        score_reason="Overall opportunity score 90/100.",
        estimated_value="RM 250,000.00",
        estimated_value_numeric=250000.0,
        positive_reasons=["Exact MOF code match (221305) - officially confirmed scope fit."],
        negative_risks=["Limited historical data for this agency yet."],
        competitors_note="Not available - no competitor intelligence data has been collected yet.",
        agency_intelligence_note="Insufficient historical data yet (0 observations).",
        historical_pattern_note="Insufficient historical data yet (0 similar tenders found).",
        profitability_note="Estimated tender value ~RM250,000 factored with category fit.",
        checklist=RequirementsChecklist(
            budget=None,
            needs_cidb=False,
            needs_iso=False,
            needs_presentation=False,
            needs_company_profile=False,
            needs_bank_guarantee=False,
            needs_past_experience=False,
            needs_technical_proposal=False,
            winning_probability=90,
            summary="No requirements detected yet.",
        ),
        readiness=_readiness(),
    )
    defaults.update(overrides)
    return OpportunityScore(**defaults)


def _readiness():
    return TenderReadiness(
        cidb_ready=True, cidb_evidence=[], iso_ready=True, iso_evidence=[],
        bank_guarantee_ready=True, financial_evidence=[], past_experience_ready=True,
        past_experience_evidence=[], company_profile_ready=True, company_profile_evidence=[],
        overall_ready=True, readiness_percentage=100, gaps=[], reminders=[],
    )


def _dossier(**overrides):
    checklist = RequirementsChecklist(
        budget=None, needs_cidb=False, needs_iso=False, needs_presentation=False,
        needs_company_profile=False, needs_bank_guarantee=False, needs_past_experience=False,
        needs_technical_proposal=False, winning_probability=72, summary="x",
    )
    defaults = dict(
        source_id="eperolehan",
        tender_ref="eperolehan:1",
        title="Manual Review Tender",
        agency="Manual Review Agency",
        detail_url=None,
        why_manual_review="Manual review required.",
        predicted_match_probability=40,
        predicted_mof_codes=[PredictedMofCode(code="221305", description="Stage setup", keyword_hits=["stage"])],
        predicted_capabilities=["Stage setup"],
        download_instructions="Go to the notice board.",
        checklist=checklist,
        readiness=_readiness(),
        closing_date="20/07/2026",
        recommended_action="Worth reviewing.",
    )
    defaults.update(overrides)
    return ManualReviewDossier(**defaults)


def test_render_report_to_excel_writes_both_sheets(tmp_path):
    output_path = tmp_path / "report.xlsx"

    result = render_report_to_excel([_score()], [_dossier()], output_path)

    assert result == output_path
    assert output_path.exists()

    workbook = load_workbook(output_path)
    assert workbook.sheetnames == ["Opportunities", "Manual Review"]


def test_opportunities_sheet_contains_expected_data(tmp_path):
    output_path = tmp_path / "report.xlsx"
    render_report_to_excel([_score()], [], output_path)

    workbook = load_workbook(output_path)
    sheet = workbook["Opportunities"]

    header = [cell.value for cell in sheet[1]]
    assert header == [
        "Title", "Agency", "Source", "Closing Date", "Estimated Value",
        "Winning Probability", "Tier", "Matching MOF", "Positive Reasons",
        "Negative Risks", "Competitors", "Risk Level", "Recommended Action",
    ]

    row = [cell.value for cell in sheet[2]]
    assert row[0] == "Sample Tender"
    assert row[1] == "Sample Agency"
    assert row[4] == "RM 250,000.00"
    assert row[5] == "90%"
    assert row[7] == "221305"


def test_manual_review_sheet_contains_expected_data(tmp_path):
    output_path = tmp_path / "report.xlsx"
    render_report_to_excel([], [_dossier()], output_path)

    workbook = load_workbook(output_path)
    sheet = workbook["Manual Review"]

    header = [cell.value for cell in sheet[1]]
    assert header == [
        "Title", "Agency", "Source", "Estimated Match %", "Estimated MOF",
        "Estimated Capabilities", "Closing Date", "Recommended Action",
    ]

    row = [cell.value for cell in sheet[2]]
    assert row[0] == "Manual Review Tender"
    assert row[3] == 72
    assert "221305" in row[4]


def test_render_report_to_excel_handles_empty_lists(tmp_path):
    output_path = tmp_path / "report.xlsx"
    render_report_to_excel([], [], output_path)

    workbook = load_workbook(output_path)
    assert workbook["Opportunities"].max_row == 1  # header only
    assert workbook["Manual Review"].max_row == 1


def test_render_report_to_excel_creates_parent_directories(tmp_path):
    output_path = tmp_path / "nested" / "dir" / "report.xlsx"
    render_report_to_excel([], [], output_path)
    assert output_path.exists()
