import logging
from datetime import date

from fais_agent.matcher.config import load_negative_keywords
from fais_agent.matcher.engine import match_tender
from fais_agent.monitor.models import TenderListing
from fais_agent.monitor.sources import TenderSource
from fais_agent.profile.models import MofCode
from fais_agent.reporter import service
from fais_agent.reporter.engine import HIGH_PRIORITY_MIN_SCORE
from fais_agent.scorer.config import load_scoring_context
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
        history_path=tmp_path / "history.jsonl",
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

    # ePerolehan's parser always needs manual review (no automated download
    # path), but a dossier is only built for tenders that clear the
    # relevance bar (matcher.relevance.assess_relevance): "TENDER FOR
    # STAGE SETUP SERVICES" has an exact MOF code (Tier A, always
    # included); "IRRELEVANT MEDICAL SUPPLIES TENDER" has no MOF code and
    # trips the "medical supply" negative keyword (Tier D, excluded) -
    # exactly the class of irrelevant tender this relevance engine exists
    # to keep out of the report.
    manual_review = content.split("# Manual Review Required")[1]
    assert "TENDER FOR STAGE SETUP SERVICES" in manual_review
    assert "IRRELEVANT MEDICAL SUPPLIES TENDER" not in manual_review
    assert "https://example.com" in manual_review
    assert "Estimated confidence" in manual_review
    assert "Requirements checklist" in manual_review
    assert "Winning Probability" in manual_review

    # "TENDER FOR STAGE SETUP SERVICES" matched (exact MOF code), so its
    # Winning Probability must reuse the exact same Phase 6 opportunity_score
    # the scorer would compute for it, not some second, independent estimate.
    # Uses a separate, still-empty history file for this recomputation - the
    # real run's own history_path was ALSO empty at the moment it scored (the
    # append only happens after scoring), so this is what it actually saw.
    match = match_tender(
        listings[0],
        [MofCode(code="221305", description="Stage setup")],
        {"221305": ["stage setup"]},
        load_negative_keywords(),
    )
    context = load_scoring_context(history_path=tmp_path / "empty_history_for_check.jsonl")
    expected = score_opportunity(match, context, today=today)
    assert f"**Winning Probability:** {expected.opportunity_score}%" in manual_review

    # side-effect files should also land in the redirected test paths, not the real project
    assert matched_path.exists()
    assert scored_path.exists()


def test_generate_daily_report_notifies_telegram_with_correct_summary(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])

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
        return []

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
        history_path=tmp_path / "history.jsonl",
    )

    assert captured["report_date"] == today
    assert captured["total_scanned"] == 2
    assert captured["matched_count"] == 1
    # "IRRELEVANT MEDICAL SUPPLIES TENDER" trips the "medical supply"
    # negative keyword and has no MOF code - excluded by the relevance
    # engine, so only "TENDER FOR STAGE SETUP SERVICES" (exact MOF match,
    # Tier A) gets a dossier.
    assert len(captured["manual_review_dossiers"]) == 1
    assert captured["manual_review_dossiers"][0].tender_ref == "a"
    for dossier in captured["manual_review_dossiers"]:
        assert dossier.recommended_action is not None
    assert len(captured["top_scores"]) == 1
    assert captured["top_scores"][0].title == "TENDER FOR STAGE SETUP SERVICES"

    # no local file path is ever sent as text - the report goes out as a
    # real PDF (and Excel) document attachment instead
    assert "report_path" not in captured
    assert captured["report_pdf_path"] == output_path.with_suffix(".pdf")
    assert captured["report_pdf_path"].exists()
    assert captured["report_excel_path"] == output_path.with_suffix(".xlsx")
    assert captured["report_excel_path"].exists()

    expected_high_priority = int(
        captured["top_scores"][0].opportunity_score >= HIGH_PRIORITY_MIN_SCORE
    )
    assert captured["high_priority_count"] == expected_high_priority

    # "a" has an exact MOF code from the source; "b" has none and doesn't
    # match any keyword either ("medical supplies" != "stage setup")
    assert captured["exact_match_count"] == 1
    assert captured["ai_estimated_match_count"] == 0
    assert captured["ignored_count"] == 1

    # Proposal Readiness is computed fresh per top opportunity, one
    # TenderReadiness per top_score, even though this tender never got a
    # Manual Review dossier's readiness computed for it directly
    assert len(captured["top_readiness"]) == len(captured["top_scores"])

    # no data/awards/awards.json exists in this isolated tmp_path run
    assert captured["recent_awards"] == []


def test_generate_daily_report_hides_weak_opportunities_from_telegram(tmp_path, monkeypatch):
    """A keyword-only match with a weak opportunity_score (<60) must not
    appear in Telegram's Top 5 Opportunities, even if it's the best (or
    only) match that day - the whole point of this stricter matching pass
    is that Telegram stops showing weak/irrelevant-scope tenders. It still
    gets scored and saved to scored_opportunities_path for the full
    Markdown report/Excel export, just not pushed to the Telegram digest.
    """
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])

    listings = [_listing("a", "TENDER FOR STAGE SETUP ONLY", mof_code=None)]
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: listings)
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {"221305": ["stage setup"]})

    captured = {}
    monkeypatch.setattr(
        service, "send_daily_report_notification", lambda **kwargs: (captured.update(kwargs), [])[1]
    )

    scored_path = tmp_path / "scored_opportunities.json"
    service.generate_daily_report(
        today=date(2026, 7, 8),
        output_dir=tmp_path / "reports",
        raw_data_dir=tmp_path / "raw",
        download_metadata_dir=tmp_path / "downloads",
        matched_tenders_path=tmp_path / "matched_tenders.json",
        scored_opportunities_path=scored_path,
        telegram_config_path=tmp_path / "notifications.yaml",
        telegram_env_path=tmp_path / ".env",
        manual_review_dossiers_path=tmp_path / "manual_review_dossiers.json",
        manual_review_analyses_dir=tmp_path / "document_analyses",
        uploads_dir=tmp_path / "uploads",
        history_path=tmp_path / "history.jsonl",
    )

    from fais_agent.scorer import storage as scorer_storage

    all_scores = scorer_storage.load_scores(scored_path)
    assert len(all_scores) == 1
    assert all_scores[0].opportunity_score < 60  # confirms the test setup is genuinely weak

    # weak, non-exact match - excluded from what Telegram sees
    assert captured["top_scores"] == []


def test_generate_daily_report_computes_opportunity_readiness_from_title_text(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(
        service,
        "fetch_all_current_listings",
        lambda: [_listing("a", "TENDER REQUIRES CIDB REGISTRATION", mof_code="221305")],
    )
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    captured = {}
    monkeypatch.setattr(service, "send_daily_report_notification", lambda **kwargs: captured.update(kwargs))

    service.generate_daily_report(
        today=date(2026, 7, 8),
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
        history_path=tmp_path / "history.jsonl",
        knowledge_dir=tmp_path / "knowledge",  # empty knowledge base - nothing on file
    )

    assert len(captured["top_readiness"]) == 1
    readiness = captured["top_readiness"][0]
    assert readiness.cidb_ready is False  # needed (title says so) but no CIDB cert on file
    assert readiness.overall_ready is False


def test_generate_daily_report_reads_real_awards_file_when_present(tmp_path, monkeypatch):
    import json

    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: [])
    monkeypatch.setattr(service, "load_mof_codes", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    awards_path = tmp_path / "awards.json"
    awards_path.write_text(
        json.dumps(
            [
                {
                    "agency": "Tourism Malaysia",
                    "tender_title": "International Roadshow 2026",
                    "winner_company": "Example Sdn Bhd",
                    "award_amount": "RM 250,000.00",
                    "award_date": "01/07/2026",
                    "source_url": "https://myprocurement.treasury.gov.my/keputusan/tender/123",
                    "linked_tender_ref": None,
                }
            ]
        ),
        encoding="utf-8",
    )

    captured = {}
    monkeypatch.setattr(service, "send_daily_report_notification", lambda **kwargs: captured.update(kwargs))

    service.generate_daily_report(
        today=date(2026, 7, 8),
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
        history_path=tmp_path / "history.jsonl",
        awards_path=awards_path,
    )

    assert len(captured["recent_awards"]) == 1
    assert captured["recent_awards"][0].winner_company == "Example Sdn Bhd"


def test_generate_daily_report_defaults_today_when_not_given(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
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
        history_path=tmp_path / "history.jsonl",
    )

    assert output_path.exists()
    assert output_path.name.endswith("-executive-report.md")


def test_generate_daily_report_logs_each_pipeline_stage(tmp_path, monkeypatch, caplog):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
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
            history_path=tmp_path / "history.jsonl",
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
            history_path=tmp_path / "history.jsonl",
        )

    assert output_path.exists()
    messages = " | ".join(record.message for record in caplog.records)
    assert "Telegram notification raised an unexpected error" in messages


def test_generate_daily_report_survives_pdf_render_failure(tmp_path, monkeypatch, caplog):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: [])
    monkeypatch.setattr(service, "load_mof_codes", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    def broken_pdf(report_text, output_path):
        raise RuntimeError("fpdf2 exploded")

    monkeypatch.setattr(service, "render_report_to_pdf", broken_pdf)

    captured = {}
    monkeypatch.setattr(
        service, "send_daily_report_notification",
        lambda **kwargs: (captured.update(kwargs), [])[1],
    )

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
            history_path=tmp_path / "history.jsonl",
        )

    assert output_path.exists()  # the .md report still gets written
    assert captured["report_pdf_path"] is None  # skipped, not a broken path
    assert captured["report_excel_path"] is not None  # Excel still generated fine
    messages = " | ".join(record.message for record in caplog.records)
    assert "Rendering the report to PDF failed" in messages


def test_generate_daily_report_survives_excel_render_failure(tmp_path, monkeypatch, caplog):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: [])
    monkeypatch.setattr(service, "load_mof_codes", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    def broken_excel(scores, manual_review_dossiers, output_path):
        raise RuntimeError("openpyxl exploded")

    monkeypatch.setattr(service, "render_report_to_excel", broken_excel)

    captured = {}
    monkeypatch.setattr(
        service, "send_daily_report_notification",
        lambda **kwargs: (captured.update(kwargs), [])[1],
    )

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
            history_path=tmp_path / "history.jsonl",
        )

    assert output_path.exists()  # the .md report still gets written
    assert captured["report_pdf_path"] is not None  # PDF still generated fine
    assert captured["report_excel_path"] is None  # skipped, not a broken path
    messages = " | ".join(record.message for record in caplog.records)
    assert "Rendering the report to Excel failed" in messages


def test_generate_daily_report_appends_matched_tenders_to_history_archive(tmp_path, monkeypatch):
    from fais_agent.intelligence.history_store import load_history

    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(
        service,
        "fetch_all_current_listings",
        lambda: [_listing("a", "TENDER FOR STAGE SETUP SERVICES", mof_code="221305")],
    )
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {"221305": ["stage setup"]})
    monkeypatch.setattr(
        service, "send_daily_report_notification", lambda **kwargs: (kwargs, [])[1]
    )

    history_path = tmp_path / "history.jsonl"
    service.generate_daily_report(
        today=date(2026, 7, 8),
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
        history_path=history_path,
    )

    history = load_history(history_path)
    assert len(history) == 1
    assert history[0].tender_ref == "a"
    assert history[0].agency == "Sample Agency"


def test_generate_daily_report_does_not_duplicate_history_for_a_still_open_tender(tmp_path, monkeypatch):
    """The same tender still open on a second day's run must not be
    appended to the history archive a second time (see
    intelligence/history_store.py's first-seen-only write policy) - a
    real production concern since run_daily.py runs unattended every day
    and re-scores every currently-listed tender every time.
    """
    from fais_agent.intelligence.history_store import load_history

    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(
        service,
        "fetch_all_current_listings",
        lambda: [_listing("a", "TENDER FOR STAGE SETUP SERVICES", mof_code="221305")],
    )
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {"221305": ["stage setup"]})
    monkeypatch.setattr(
        service, "send_daily_report_notification", lambda **kwargs: (kwargs, [])[1]
    )

    history_path = tmp_path / "history.jsonl"
    kwargs = dict(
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
        history_path=history_path,
    )

    service.generate_daily_report(today=date(2026, 7, 8), **kwargs)
    service.generate_daily_report(today=date(2026, 7, 9), **kwargs)

    history = load_history(history_path)
    assert len(history) == 1
