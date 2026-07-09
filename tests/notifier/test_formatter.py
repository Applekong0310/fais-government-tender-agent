from datetime import date
from pathlib import Path

from fais_agent.manual_review.models import (
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)
from fais_agent.notifier.formatter import (
    TOP_MANUAL_REVIEW_LIMIT,
    build_manual_review_alert_message,
    build_summary_message,
    build_test_message,
)
from fais_agent.scorer.models import OpportunityScore

TODAY = date(2026, 7, 9)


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
        factor_scores={"mof_match": 100},
        opportunity_score=90,
        star_rating="★★★★★",
        risk_level="low",
        recommended_action="Strongly recommended.",
        score_reason="Overall opportunity score 90/100.",
    )
    defaults.update(overrides)
    return OpportunityScore(**defaults)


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


def _dossier(tender_ref="eperolehan:1", winning_probability=40, **overrides):
    checklist = RequirementsChecklist(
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
    defaults = dict(
        source_id="eperolehan",
        tender_ref=tender_ref,
        title="Sample tender",
        agency="Sample Agency",
        detail_url=None,
        why_manual_review="Manual review required.",
        predicted_match_probability=40,
        predicted_mof_codes=[
            PredictedMofCode(code="221305", description="Stage setup", keyword_hits=["stage setup"])
        ],
        predicted_capabilities=["Stage setup"],
        download_instructions="Go to the notice board.",
        checklist=checklist,
        readiness=_readiness(),
        closing_date="20/07/2026",
        recommended_action="Worth reviewing - assess fit and resource availability before committing.",
    )
    defaults.update(overrides)
    return ManualReviewDossier(**defaults)


def test_message_includes_all_required_fields():
    report_path = Path("reports") / "2026-07-09-executive-report.md"
    message = build_summary_message(
        report_date=TODAY,
        total_scanned=80,
        matched_count=5,
        high_priority_count=2,
        manual_review_dossiers=[_dossier(f"a:{i}") for i in range(20)],
        top_scores=[_score()],
        report_path=report_path,
    )

    assert "09 July 2026" in message
    assert "Tenders scanned: 80" in message
    assert "Matched tenders: 5" in message
    assert "High priority opportunities: 2" in message
    assert "Manual Review Summary: 20 tender(s) need manual review today." in message
    assert "Sample Tender" in message
    assert "Sample Agency" in message
    assert "90/100" in message
    assert str(report_path) in message


def test_message_limits_to_top_three_opportunities():
    scores = [
        _score(tender_ref=f"myprocurement:{i}", title=f"Tender {i}", opportunity_score=100 - i)
        for i in range(5)
    ]

    message = build_summary_message(
        report_date=TODAY,
        total_scanned=10,
        matched_count=5,
        high_priority_count=5,
        manual_review_dossiers=[],
        top_scores=scores,
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    assert "Tender 0" in message
    assert "Tender 1" in message
    assert "Tender 2" in message
    assert "Tender 3" not in message
    assert "Tender 4" not in message


def test_message_handles_no_opportunities():
    message = build_summary_message(
        report_date=TODAY,
        total_scanned=10,
        matched_count=0,
        high_priority_count=0,
        manual_review_dossiers=[],
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    assert "Top opportunities: none today." in message


def test_message_handles_no_manual_review_tenders():
    message = build_summary_message(
        report_date=TODAY,
        total_scanned=10,
        matched_count=0,
        high_priority_count=0,
        manual_review_dossiers=[],
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    assert "Manual Review Summary: 0 tender(s) need manual review today." in message
    assert "Top" not in message.split("Manual Review Summary")[1].split("Full report")[0]


def test_manual_review_section_shows_all_required_fields_per_tender():
    dossier = _dossier(
        "eperolehan:1",
        title="TENDER FOR STAGE SETUP SERVICES",
        agency="Jabatan Belia dan Sukan",
        winning_probability=72,
        closing_date="20/07/2026",
        recommended_action="Recommended - review the tender details and prepare a bid.",
    )

    message = build_summary_message(
        report_date=TODAY,
        total_scanned=10,
        matched_count=0,
        high_priority_count=0,
        manual_review_dossiers=[dossier],
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    assert "TENDER FOR STAGE SETUP SERVICES" in message
    assert "Agency: Jabatan Belia dan Sukan" in message
    assert "AI Estimated Match: 72%" in message
    assert "Estimated MOF Code(s): 221305 (Stage setup)" in message
    assert "Estimated Capabilities: Stage setup" in message
    assert "Closing Date: 20/07/2026" in message
    assert "Recommended Action: Recommended - review the tender details and prepare a bid." in message


def test_manual_review_section_handles_missing_predictions_gracefully():
    dossier = _dossier(
        "eperolehan:1",
        predicted_mof_codes=[],
        predicted_capabilities=[],
        closing_date=None,
        recommended_action=None,
    )

    message = build_summary_message(
        report_date=TODAY,
        total_scanned=10,
        matched_count=0,
        high_priority_count=0,
        manual_review_dossiers=[dossier],
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    assert "Estimated MOF Code(s): None identified" in message
    assert "Estimated Capabilities: None identified" in message
    assert "Closing Date: Not stated" in message
    assert "Recommended Action: Not available - review manually." in message


def test_manual_review_section_ranks_by_ai_score_not_input_order():
    low = _dossier("a", title="Low Score Tender", winning_probability=10)
    high = _dossier("b", title="High Score Tender", winning_probability=95)

    message = build_summary_message(
        report_date=TODAY,
        total_scanned=10,
        matched_count=0,
        high_priority_count=0,
        manual_review_dossiers=[low, high],
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    assert message.index("High Score Tender") < message.index("Low Score Tender")


def test_manual_review_section_caps_at_five_and_shows_overflow_message():
    dossiers = [
        _dossier(f"t:{i}", title=f"Manual Review Tender {i}", winning_probability=100 - i)
        for i in range(8)
    ]

    message = build_summary_message(
        report_date=TODAY,
        total_scanned=10,
        matched_count=0,
        high_priority_count=0,
        manual_review_dossiers=dossiers,
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    for i in range(TOP_MANUAL_REVIEW_LIMIT):
        assert f"Manual Review Tender {i}" in message
    for i in range(TOP_MANUAL_REVIEW_LIMIT, 8):
        assert f"Manual Review Tender {i}" not in message

    assert "...and 3 more Manual Review tenders." in message
    assert "See today's Executive Report for the full list." in message


def test_manual_review_section_no_overflow_message_when_five_or_fewer():
    dossiers = [_dossier(f"t:{i}", title=f"Manual Review Tender {i}") for i in range(3)]

    message = build_summary_message(
        report_date=TODAY,
        total_scanned=10,
        matched_count=0,
        high_priority_count=0,
        manual_review_dossiers=dossiers,
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    assert "more Manual Review tenders" not in message


def test_manual_review_alert_message_matches_required_format():
    dossier = _dossier(
        "eperolehan:1",
        title="International Roadshow 2026",
        agency="Tourism Malaysia",
        winning_probability=93,
    )

    message = build_manual_review_alert_message(dossier)

    assert "\U0001f3af FAIS Tender Intelligence" in message
    assert "Agency:\nTourism Malaysia" in message
    assert "Website:\nePerolehan" in message
    assert "Tender:\nInternational Roadshow 2026" in message
    assert "AI Match:\n93%" in message
    assert "Status:\n⚠ Manual Download Required" in message
    assert "Public Documents:\n✓ Notice\n✗ RFQ (Login Required)\n✗ BOQ (Login Required)" in message
    assert "AI Recommendation:\nPlease log in and download:\n1. RFQ\n2. BOQ\n3. Specification" in message
    assert "After downloading, place the files into:\nuploads/Tourism Malaysia/" in message
    assert "AI will automatically:" in message
    assert "✔ Estimate winning probability" in message

    # old flat "Please download: ✅ RFQ ..." checklist is gone, replaced by
    # the Public Documents / AI Recommendation split
    assert "Please download:\n✅" not in message


def test_manual_review_alert_message_sanitizes_agency_for_folder_name():
    dossier = _dossier(
        "eperolehan:1", title="T", agency="JKN Pulau Pinang / Hospital: Test?"
    )

    message = build_manual_review_alert_message(dossier)

    assert "uploads/JKN Pulau Pinang Hospital Test/" in message


def test_manual_review_alert_message_uses_myprocurement_display_name():
    dossier = _dossier(
        "myprocurement:1", title="T", agency="Agency X", source_id="myprocurement"
    )

    message = build_manual_review_alert_message(dossier)

    assert "Website:\nMyProcurement" in message


def test_build_test_message_matches_required_format():
    message = build_test_message()

    assert message.startswith("------------------------------------")
    assert message.endswith("------------------------------------")
    assert "\U0001f916 FAIS Government Intelligence" in message
    assert "Telegram connection successful." in message
    assert "System Status:" in message
    assert "✅ Tender Monitor" in message
    assert "✅ Matching Engine" in message
    assert "✅ Executive Report" in message
    assert "✅ Telegram Notification" in message
    assert "Ready for production." in message
