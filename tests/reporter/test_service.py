import logging
from datetime import date

from fais_agent.matcher.engine import match_tender
from fais_agent.monitor.models import TenderListing
from fais_agent.monitor.sources import TenderSource
from fais_agent.profile.models import MofCode
from fais_agent.reporter import service
from fais_agent.reporter.engine import HIGH_PRIORITY_MIN_SCORE
from fais_agent.scorer.config import AgencyPreferences
from fais_agent.scorer.engine import score_opportunity


def _listing(ref, title, mof_code=None):
    return TenderListing(
        source_id="src", tender_ref=ref, title=title, agency="Sample Agency", mof_code=mof_code
    )


def test_generate_daily_report_writes_expected_filename_and_content(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "load_capabilities", lambda *a, **k: [])

    listings = [
        _listing("a", "TENDER FOR STAGE SETUP SERVICES", mof_code="221305"),
        _listing("b", "IRRELEVANT MEDICAL SUPPLIES TENDER", mof_code=None),
    ]
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: listings)
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {"221305": ["stage setup"]})

    reports_dir = tmp_path / "reports"
    raw_dir = tmp_path / "raw"
    downloads_metadata_dir = tmp_path / "downloads"
    matched_path = tmp_path / "matched_tenders.json"
    scored_path = tmp_path / "scored_opportunities.json"

    today = date(2026, 7, 8)
    output_path = service.generate_daily_report(
        today=today,
        output_dir=reports_dir,
        raw_data_dir=raw_dir,
        download_metadata_dir=downloads_metadata_dir,
        matched_tenders_path=matched_path,
        scored_opportunities_path=scored_path,
        # nonexistent paths - must never read the real config/.env or send a
        # real Telegram message just because a test forgot to redirect them
        telegram_config_path=tmp_path / "notifications.yaml",
        telegram_env_path=tmp_path / ".env",
        manual_review_dossiers_path=tmp_path / "manual_review_dossiers.json",
        manual_review_analyses_dir=tmp_path / "document_analyses",
        uploads_dir=tmp_path / "uploads",
    )

    assert output_path == reports_dir / "2026-07-08-executive-report.md"
    assert output_path.exists()

    content = output_path.read_text(encoding="utf-8")
    assert "# Executive Summary" in content
    assert "**Total tenders scanned:** 2" in content
    assert "**Total matched:** 1" in content
    assert "TENDER FOR STAGE SETUP SERVICES" in content

    top_opportunities = content.split("# Top Opportunities")[1].split("# Medium Opportunities")[0]
    assert "IRRELEVANT MEDICAL SUPPLIES TENDER" not in top_opportunities

    # ePerolehan's parser always needs manual review (no automated download path) -
    # the Manual Review AI dossier covers BOTH listings, even the zero-match one,
    # since a human reviewing by hand benefits from a probability estimate either way.
    manual_review = content.split("# Manual Review Required")[1].split("# AI Recommendations")[0]
    assert "TENDER FOR STAGE SETUP SERVICES" in manual_review
    assert "IRRELEVANT MEDICAL SUPPLIES TENDER" in manual_review
    assert "https://example.com" in manual_review
    assert "Estimated confidence" in manual_review
    assert "Requirements checklist" in manual_review
    assert "Winning Probability" in manual_review

    # "TENDER FOR STAGE SETUP SERVICES" matched (exact MOF code), so its
    # Winning Probability must reuse the exact same Phase 6 opportunity_score
    # the scorer would compute for it, not some second, independent estimate.
    match = match_tender(
        listings[0],
        [MofCode(code="221305", description="Stage setup")],
        {"221305": ["stage setup"]},
    )
    expected = score_opportunity(
        match, [], {"221305": ["stage setup"]}, AgencyPreferences([], []), today=today
    )
    assert f"**Winning Probability:** {expected.opportunity_score}%" in manual_review

    # side-effect files should also land in the redirected test paths, not the real project
    assert matched_path.exists()
    assert scored_path.exists()


def test_generate_daily_report_notifies_telegram_with_correct_summary(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "load_capabilities", lambda *a, **k: [])

    listings = [
        _listing("a", "TENDER FOR STAGE SETUP SERVICES", mof_code="221305"),
        _listing("b", "IRRELEVANT MEDICAL SUPPLIES TENDER", mof_code=None),
    ]
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: listings)
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {"221305": ["stage setup"]})

    captured = {}

    def fake_notify(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(service, "send_daily_report_notification", fake_notify)

    today = date(2026, 7, 8)
    output_path = service.generate_daily_report(
        today=today,
        output_dir=tmp_path / "reports",
        raw_data_dir=tmp_path / "raw",
        download_metadata_dir=tmp_path / "downloads",
        matched_tenders_path=tmp_path / "matched_tenders.json",
        scored_opportunities_path=tmp_path / "scored_opportunities.json",
        # only the digest send (send_daily_report_notification) is mocked
        # above - the new per-tender Manual Review alerts still go through
        # the real send path, so these must stay isolated too
        telegram_config_path=tmp_path / "notifications.yaml",
        telegram_env_path=tmp_path / ".env",
        manual_review_dossiers_path=tmp_path / "manual_review_dossiers.json",
        manual_review_analyses_dir=tmp_path / "document_analyses",
        uploads_dir=tmp_path / "uploads",
    )

    assert captured["report_date"] == today
    assert captured["total_scanned"] == 2
    assert captured["matched_count"] == 1
    assert len(captured["manual_review_dossiers"]) == 2
    for dossier in captured["manual_review_dossiers"]:
        assert dossier.recommended_action is not None
    assert len(captured["top_scores"]) == 1
    assert captured["top_scores"][0].title == "TENDER FOR STAGE SETUP SERVICES"
    assert captured["report_path"] == output_path

    expected_high_priority = int(
        captured["top_scores"][0].opportunity_score >= HIGH_PRIORITY_MIN_SCORE
    )
    assert captured["high_priority_count"] == expected_high_priority


def test_generate_daily_report_defaults_today_when_not_given(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "load_capabilities", lambda *a, **k: [])
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: [])
    monkeypatch.setattr(service, "load_mof_codes", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    output_path = service.generate_daily_report(
        output_dir=tmp_path / "reports",
        raw_data_dir=tmp_path / "raw",
        download_metadata_dir=tmp_path / "downloads",
        matched_tenders_path=tmp_path / "matched_tenders.json",
        scored_opportunities_path=tmp_path / "scored_opportunities.json",
        telegram_config_path=tmp_path / "notifications.yaml",
        telegram_env_path=tmp_path / ".env",
        manual_review_dossiers_path=tmp_path / "manual_review_dossiers.json",
        manual_review_analyses_dir=tmp_path / "document_analyses",
        uploads_dir=tmp_path / "uploads",
    )

    assert output_path.exists()
    assert output_path.name.endswith("-executive-report.md")


def test_generate_daily_report_logs_each_pipeline_stage(tmp_path, monkeypatch, caplog):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "load_capabilities", lambda *a, **k: [])
    monkeypatch.setattr(
        service,
        "fetch_all_current_listings",
        lambda: [_listing("a", "TENDER FOR STAGE SETUP SERVICES", mof_code="221305")],
    )
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {"221305": ["stage setup"]})

    with caplog.at_level(logging.INFO, logger="fais_agent.reporter.service"):
        service.generate_daily_report(
            today=date(2026, 7, 9),
            output_dir=tmp_path / "reports",
            raw_data_dir=tmp_path / "raw",
            download_metadata_dir=tmp_path / "downloads",
            matched_tenders_path=tmp_path / "matched_tenders.json",
            scored_opportunities_path=tmp_path / "scored_opportunities.json",
            telegram_config_path=tmp_path / "notifications.yaml",
            telegram_env_path=tmp_path / ".env",
            manual_review_dossiers_path=tmp_path / "manual_review_dossiers.json",
            manual_review_analyses_dir=tmp_path / "document_analyses",
            uploads_dir=tmp_path / "uploads",
        )

    messages = " | ".join(record.message for record in caplog.records)
    assert "Daily pipeline started" in messages
    assert "Fetched 1 tender listing(s)" in messages
    assert "Scored 1 opportunity" in messages
    assert "Executive report written to" in messages
    assert "Daily pipeline finished successfully" in messages


def test_generate_daily_report_survives_notification_error(tmp_path, monkeypatch, caplog):
    """A Telegram/notification failure must never stop the report from being
    generated and returned - even an unexpected exception from the
    notification call itself must be swallowed, not just a graceful
    NotificationResult(sent=False, ...).
    """
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "load_capabilities", lambda *a, **k: [])
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: [])
    monkeypatch.setattr(service, "load_mof_codes", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    def broken_notify(**kwargs):
        raise ConnectionError("Telegram API unreachable")

    monkeypatch.setattr(service, "send_daily_report_notification", broken_notify)

    with caplog.at_level(logging.WARNING, logger="fais_agent.reporter.service"):
        output_path = service.generate_daily_report(
            today=date(2026, 7, 9),
            output_dir=tmp_path / "reports",
            raw_data_dir=tmp_path / "raw",
            download_metadata_dir=tmp_path / "downloads",
            matched_tenders_path=tmp_path / "matched_tenders.json",
            scored_opportunities_path=tmp_path / "scored_opportunities.json",
            telegram_config_path=tmp_path / "notifications.yaml",
            telegram_env_path=tmp_path / ".env",
            manual_review_dossiers_path=tmp_path / "manual_review_dossiers.json",
            manual_review_analyses_dir=tmp_path / "document_analyses",
            uploads_dir=tmp_path / "uploads",
        )

    assert output_path.exists()
    messages = " | ".join(record.message for record in caplog.records)
    assert "Telegram notification raised an unexpected error" in messages
