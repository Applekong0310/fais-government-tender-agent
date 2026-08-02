from datetime import date, datetime

from fais_agent.awards.models import AwardResult
from fais_agent.manual_review.models import (
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)
from fais_agent.notifier.formatter import (
    HIGH_PRIORITY_MIN_SCORE,
    build_daily_digest_messages,
    build_manual_review_alert_message,
    build_pipeline_status_message,
    build_test_message,
)
from fais_agent.scorer.models import OpportunityScore

TODAY = date(2026, 7, 9)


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
        winning_probability=90,
        summary="No requirements detected yet.",
    )
    defaults.update(overrides)
    return RequirementsChecklist(**defaults)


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


def _award(**overrides):
    defaults = dict(
        agency="Tourism Malaysia",
        tender_title="International Roadshow 2026",
        winner_company="Example Sdn Bhd",
        award_amount="RM 250,000.00",
        award_date="01/07/2026",
        source_url="https://myprocurement.treasury.gov.my/keputusan/tender/123",
        linked_tender_ref=None,
    )
    defaults.update(overrides)
    return AwardResult(**defaults)


def _build_messages(**overrides) -> list[str]:
    defaults = dict(
        report_date=TODAY,
        total_scanned=10,
        matched_count=0,
        exact_match_count=0,
        ai_estimated_match_count=0,
        ignored_count=0,
        high_priority_count=0,
        manual_review_dossiers=[],
        top_scores=[],
        top_readiness=[],
        recent_awards=[],
    )
    defaults.update(overrides)
    return build_daily_digest_messages(**defaults)


def _build_message(**overrides) -> str:
    """Convenience for tests that don't care about message boundaries -
    joins every message into one string to search across.
    """
    return "\n\n".join(_build_messages(**overrides))


def test_message_includes_date_and_summary_counts():
    message = _build_message(
        total_scanned=80,
        matched_count=5,
        exact_match_count=3,
        ai_estimated_match_count=2,
        ignored_count=75,
        high_priority_count=2,
        manual_review_dossiers=[_dossier(f"a:{i}") for i in range(20)],
    )

    assert "📅 Date\n09 July 2026" in message
    assert "📊 Summary" in message
    assert "- Total tenders scanned: 80" in message
    assert "- Total exact MOF matches: 3" in message
    assert "- Total AI estimated matches: 2" in message
    assert "- Total manual review: 20" in message
    assert "- Total ignored: 75" in message


def test_no_local_file_path_anywhere_in_the_digest():
    """The digest must never include a local path (e.g. C:\\Users\\...) -
    the full report is sent separately as PDF/Excel document attachments.
    """
    message = _build_message(manual_review_dossiers=[_dossier(f"a:{i}") for i in range(20)])
    assert "Full report" not in message
    assert "C:\\" not in message


def test_top_opportunities_section_shows_all_required_fields():
    score = _score(title="Sample Tender", agency="Sample Agency", source_id="myprocurement")

    message = _build_message(top_scores=[score])

    assert "⭐ Top 5 Opportunities" in message
    assert "1. Sample Tender" in message
    assert "Agency: Sample Agency" in message
    assert "Source: MyProcurement" in message
    assert "Closing Date: 15/07/2026" in message
    assert "Estimated Value: Not stated" in message
    assert "Winning Probability: 90% (★★★★★ MUST BID)" in message
    assert "Matching MOF: 221305 (Stage setup)" in message
    assert "Positive Reasons: Exact MOF code match (221305)" in message
    assert "Negative Risks: Limited historical data" in message
    assert "Competitors: Not available" in message
    assert "Recommended Action: MUST BID" in message


def test_top_opportunities_section_limits_to_five():
    scores = [
        _score(tender_ref=f"myprocurement:{i}", title=f"Tender {i}", opportunity_score=100 - i)
        for i in range(7)
    ]

    message = _build_message(top_scores=scores)

    for i in range(5):
        assert f"Tender {i}" in message
    for i in range(5, 7):
        assert f"Tender {i}" not in message


def test_top_opportunities_section_handles_no_opportunities():
    message = _build_message()
    assert "No matched opportunities today." in message


def test_top_opportunities_section_handles_keyword_only_match():
    score = _score(matched_mof_codes=[], matched_mof_code=None, matched_mof_description=None)
    message = _build_message(top_scores=[score])
    assert "Matching MOF: N/A (keyword relevance only)" in message


def test_manual_review_section_shows_all_required_fields_per_tender():
    dossier = _dossier(
        "eperolehan:1",
        title="TENDER FOR STAGE SETUP SERVICES",
        agency="Jabatan Belia dan Sukan",
        source_id="eperolehan",
        winning_probability=72,
        closing_date="20/07/2026",
        recommended_action="Recommended - review the tender details and prepare a bid.",
        checklist=RequirementsChecklist(
            budget=None,
            needs_cidb=True,
            needs_iso=False,
            needs_presentation=False,
            needs_company_profile=False,
            needs_bank_guarantee=True,
            needs_past_experience=False,
            needs_technical_proposal=False,
            winning_probability=72,
            summary="Detected requirement(s): CIDB registration, Bank guarantee.",
        ),
    )

    message = _build_message(manual_review_dossiers=[dossier])

    assert "⭐ Manual Review" in message
    assert "TENDER FOR STAGE SETUP SERVICES" in message
    assert "Agency: Jabatan Belia dan Sukan" in message
    assert "Source: ePerolehan" in message
    assert "Estimated Match: 72%" in message
    assert "Estimated MOF: 221305 (Stage setup)" in message
    assert "Estimated Capabilities: Stage setup" in message
    assert "Closing Date: 20/07/2026" in message
    assert "Documents Likely Required: CIDB, Bank Guarantee" in message
    assert "Recommended Action: Recommended - review the tender details and prepare a bid." in message


def test_manual_review_section_documents_required_falls_back_when_none_detected():
    dossier = _dossier("eperolehan:1")
    message = _build_message(manual_review_dossiers=[dossier])
    assert "Documents Likely Required: None detected - confirm manually" in message


def test_manual_review_section_handles_missing_predictions_gracefully():
    dossier = _dossier(
        "eperolehan:1",
        predicted_mof_codes=[],
        predicted_capabilities=[],
        closing_date=None,
        recommended_action=None,
    )

    message = _build_message(manual_review_dossiers=[dossier])

    assert "Estimated MOF: None identified" in message
    assert "Estimated Capabilities: None identified" in message
    assert "Closing Date: Not stated" in message
    assert "Recommended Action: Not available - review manually." in message


def test_manual_review_section_ranks_by_ai_score_not_input_order():
    low = _dossier("a", title="Low Score Tender", winning_probability=10)
    high = _dossier("b", title="High Score Tender", winning_probability=95)

    message = _build_message(manual_review_dossiers=[low, high])

    assert message.index("High Score Tender") < message.index("Low Score Tender")


def test_manual_review_section_handles_no_tenders():
    message = _build_message()
    assert "No tenders need manual review today." in message


def test_manual_review_never_capped_when_more_than_five():
    """The digest must include EVERY manual review tender, never just a
    top-5 with an "...and X more" summary line.
    """
    dossiers = [
        _dossier(f"t:{i}", title=f"Manual Review Tender {i}", winning_probability=100 - i)
        for i in range(8)
    ]

    message = _build_message(manual_review_dossiers=dossiers)

    for i in range(8):
        assert f"Manual Review Tender {i}" in message
    assert "more Manual Review tenders" not in message


def test_single_message_when_five_or_fewer_manual_review_tenders():
    dossiers = [_dossier(f"t:{i}", title=f"Manual Review Tender {i}") for i in range(5)]
    messages = _build_messages(manual_review_dossiers=dossiers)

    assert len(messages) == 1
    assert "⭐ Manual Review\n" in messages[0]  # no "1-5" range label needed
    for i in range(5):
        assert f"Manual Review Tender {i}" in messages[0]


def test_splits_into_two_messages_for_six_to_ten_manual_review_tenders():
    dossiers = [
        _dossier(f"t:{i}", title=f"Manual Review Tender {i}", winning_probability=100 - i)
        for i in range(8)
    ]
    messages = _build_messages(manual_review_dossiers=dossiers)

    assert len(messages) == 2
    assert "⭐ Manual Review 1-5" in messages[0]
    for i in range(5):
        assert f"Manual Review Tender {i}" in messages[0]
    assert "⭐ Manual Review 6-10" in messages[1]
    for i in range(5, 8):
        assert f"Manual Review Tender {i}" in messages[1]


def test_splits_into_three_messages_for_eleven_to_fifteen_manual_review_tenders():
    dossiers = [
        _dossier(f"t:{i}", title=f"Manual Review Tender {i}", winning_probability=100 - i)
        for i in range(13)
    ]
    messages = _build_messages(manual_review_dossiers=dossiers)

    assert len(messages) == 3
    assert "⭐ Manual Review 11-15" in messages[2]
    for i in range(10, 13):
        assert f"Manual Review Tender {i}" in messages[2]


def test_splits_into_four_messages_with_remaining_tenders_in_message_four():
    dossiers = [
        _dossier(f"t:{i}", title=f"Manual Review Tender {i}", winning_probability=100 - i)
        for i in range(23)
    ]
    messages = _build_messages(manual_review_dossiers=dossiers)

    assert len(messages) == 4
    assert "⭐ Manual Review (Remaining)" in messages[3]
    for i in range(15, 23):
        assert f"Manual Review Tender {i}" in messages[3]
    # all 23 appear at least once (the AI Advice trailing section may
    # separately name the single best one again - that's expected, not a
    # duplicate listing) - nowhere is anything silently summarized away
    joined = "\n\n".join(messages)
    for i in range(23):
        assert f"Manual Review Tender {i}" in joined


def test_trailing_sections_attach_to_the_last_message_only():
    dossiers = [
        _dossier(f"t:{i}", title=f"Manual Review Tender {i}", winning_probability=100 - i)
        for i in range(8)
    ]
    messages = _build_messages(manual_review_dossiers=dossiers)

    assert len(messages) == 2
    assert "🏆 Recent Award Intelligence" not in messages[0]
    assert "📋 Proposal Readiness" not in messages[0]
    assert "🧠 AI Executive Advice" not in messages[0]
    assert "🏆 Recent Award Intelligence" in messages[1]
    assert "📋 Proposal Readiness" in messages[1]
    assert "🧠 AI Executive Advice" in messages[1]


def test_award_intelligence_shows_no_data_message_when_empty():
    message = _build_message()
    assert "🏆 Recent Award Intelligence" in message
    assert "No award data available yet." in message


def test_award_intelligence_shows_awards_when_present():
    award = _award(winner_company="Example Sdn Bhd", award_amount="RM 250,000.00", agency="Tourism Malaysia")
    message = _build_message(recent_awards=[award])

    assert "Winner: Example Sdn Bhd" in message
    assert "Award Value: RM 250,000.00" in message
    assert "Agency: Tourism Malaysia" in message


def test_award_intelligence_shows_not_stated_when_amount_missing():
    award = _award(award_amount=None)
    message = _build_message(recent_awards=[award])
    assert "Award Value: Not stated" in message


def test_proposal_readiness_shows_only_high_priority_tenders():
    high = _score(title="High Priority Tender", opportunity_score=HIGH_PRIORITY_MIN_SCORE)
    low = _score(tender_ref="myprocurement:2", title="Low Priority Tender", opportunity_score=HIGH_PRIORITY_MIN_SCORE - 1)

    message = _build_message(
        top_scores=[high, low],
        top_readiness=[_readiness(), _readiness()],
    )

    assert "📋 Proposal Readiness" in message
    assert "High Priority Tender" in message.split("📋 Proposal Readiness")[1].split("🧠")[0]
    assert "Low Priority Tender" not in message.split("📋 Proposal Readiness")[1].split("🧠")[0]


def test_proposal_readiness_shows_ready_and_missing():
    score = _score(title="Sample Tender", opportunity_score=90)
    readiness = _readiness(cidb_ready=False, iso_ready=True, bank_guarantee_ready=False, readiness_percentage=40)

    message = _build_message(top_scores=[score], top_readiness=[readiness])

    section = message.split("📋 Proposal Readiness")[1].split("🧠")[0]
    assert "Ready:" in section
    assert "ISO" in section.split("Ready:")[1].split("\n")[0]
    assert "Missing:" in section
    assert "CIDB" in section.split("Missing:")[1].split("\n")[0]
    assert "Bank Guarantee" in section.split("Missing:")[1].split("\n")[0]
    assert "Readiness Percentage: 40%" in section


def test_proposal_readiness_handles_no_high_priority_tenders():
    message = _build_message()
    assert "No high priority tenders today." in message


def test_ai_advice_says_yes_for_a_strong_top_opportunity():
    high = _score(title="Best Tender", agency="Agency A", opportunity_score=90, tier_label="MUST BID")
    message = _build_message(top_scores=[high], top_readiness=[_readiness()])
    section = message.split("🧠 AI Executive Advice")[1]
    assert "Would I bid? YES" in section
    assert "Why: Best Tender (Agency A) scores 90% (MUST BID)." in section
    assert "Commercial opportunity:" in section
    assert "Commercial risk:" in section
    assert "Operational risk:" in section
    assert "Preparation effort:" in section
    assert "Estimated ROI:" in section


def test_ai_advice_says_no_for_a_weak_top_opportunity():
    weak = _score(title="Weak Tender", opportunity_score=35, tier_label="IGNORE")
    message = _build_message(top_scores=[weak], top_readiness=[_readiness()])
    section = message.split("🧠 AI Executive Advice")[1]
    assert "Would I bid? NO" in section


def test_ai_advice_falls_back_to_best_manual_review_when_no_high_priority_match():
    dossier = _dossier("a", title="Manual Review Lead", agency="Agency B", winning_probability=55)
    message = _build_message(manual_review_dossiers=[dossier])
    section = message.split("🧠 AI Executive Advice")[1]
    # MAYBE, not a flat NO - there IS a live lead, just an unconfirmed one
    assert "Would I bid? MAYBE" in section
    assert "Manual Review Lead (Agency B)" in section
    assert "55%" in section
    assert "hasn't been reviewed yet" in section


def test_ai_advice_says_no_when_nothing_found_at_all():
    message = _build_message()
    section = message.split("🧠 AI Executive Advice")[1]
    assert "Would I bid? NO" in section
    assert "no relevant opportunities were found today" in section.lower()


def test_ai_advice_notes_ignored_count_without_listing_them():
    message = _build_message(ignored_count=42)
    section = message.split("🧠 AI Executive Advice")[1]
    assert "42 tender(s)" in section
    assert "already excluded" in section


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


def test_pipeline_status_message_success_format():
    run_at = datetime(2026, 7, 9, 9, 0)
    message = build_pipeline_status_message(True, run_at, "All good.")

    assert "✅ FAIS Daily Task - SUCCESS" in message
    assert "09 July 2026, 09:00" in message
    assert "All good." in message
    assert "FAILED" not in message


def test_pipeline_status_message_failure_format():
    run_at = datetime(2026, 7, 9, 9, 0)
    message = build_pipeline_status_message(False, run_at, "Error: tender site unreachable.")

    assert "❌ FAIS Daily Task - FAILED" in message
    assert "09 July 2026, 09:00" in message
    assert "Error: tender site unreachable." in message
    assert "SUCCESS" not in message
