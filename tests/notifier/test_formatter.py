from datetime import date
from pathlib import Path

from fais_agent.notifier.formatter import build_summary_message, build_test_message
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


def test_message_includes_all_required_fields():
    report_path = Path("reports") / "2026-07-09-executive-report.md"
    message = build_summary_message(
        report_date=TODAY,
        total_scanned=80,
        matched_count=5,
        high_priority_count=2,
        manual_review_count=20,
        top_scores=[_score()],
        report_path=report_path,
    )

    assert "09 July 2026" in message
    assert "Tenders scanned: 80" in message
    assert "Matched tenders: 5" in message
    assert "High priority opportunities: 2" in message
    assert "Manual review required: 20" in message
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
        manual_review_count=0,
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
        manual_review_count=0,
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
    )

    assert "Top opportunities: none today." in message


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
