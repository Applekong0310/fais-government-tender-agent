from datetime import date, datetime

import requests

from fais_agent.manual_review.models import (
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)
from fais_agent.notifier import service

TODAY = date(2026, 7, 9)


def _dossier(tender_ref="eperolehan:1", agency="Sample Agency", winning_probability=40):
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
    readiness = TenderReadiness(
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
    return ManualReviewDossier(
        source_id="eperolehan",
        tender_ref=tender_ref,
        title="Sample tender",
        agency=agency,
        detail_url=None,
        why_manual_review="Manual review required.",
        predicted_match_probability=40,
        predicted_mof_codes=[
            PredictedMofCode(code="221305", description="Stage setup", keyword_hits=["stage setup"])
        ],
        predicted_capabilities=["Stage setup"],
        download_instructions="Go to the notice board.",
        checklist=checklist,
        readiness=readiness,
        closing_date="20/07/2026",
        recommended_action="Worth reviewing.",
    )


def _write_config(tmp_path, enabled: bool):
    config_path = tmp_path / "notifications.yaml"
    config_path.write_text(f"telegram:\n  enabled: {str(enabled).lower()}\n", encoding="utf-8")
    return config_path


def _call(tmp_path, config_path, env_path, **overrides):
    defaults = dict(
        report_date=TODAY,
        total_scanned=10,
        matched_count=2,
        exact_match_count=1,
        ai_estimated_match_count=1,
        ignored_count=7,
        high_priority_count=1,
        manual_review_dossiers=[_dossier("a"), _dossier("b"), _dossier("c")],
        top_scores=[],
        top_readiness=[],
        recent_awards=[],
        config_path=config_path,
        env_path=env_path,
    )
    defaults.update(overrides)
    return service.send_daily_report_notification(**defaults)


def test_disabled_config_does_not_send(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "send_telegram_message", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("should not be called")
    ))
    config_path = _write_config(tmp_path, enabled=False)

    results = _call(tmp_path, config_path, tmp_path / "no.env")

    assert len(results) == 1
    assert results[0].sent is False
    assert "disabled" in results[0].reason.lower()


def test_enabled_but_missing_secrets_does_not_send(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(service, "send_telegram_message", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("should not be called")
    ))
    config_path = _write_config(tmp_path, enabled=True)

    results = _call(tmp_path, config_path, tmp_path / "no.env")

    assert len(results) == 1
    assert results[0].sent is False
    assert "missing" in results[0].reason.lower()


def test_enabled_and_configured_sends_message(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    captured = {}

    def fake_send(bot_token, chat_id, text):
        captured["bot_token"] = bot_token
        captured["chat_id"] = chat_id
        captured["text"] = text

    monkeypatch.setattr(service, "send_telegram_message", fake_send)

    results = _call(tmp_path, config_path, env_path)

    assert len(results) == 1
    assert results[0].sent is True
    assert captured["bot_token"] == "abc"
    assert captured["chat_id"] == "123"
    assert "Total tenders scanned: 10" in captured["text"]


def test_no_local_file_path_param_accepted_anymore(tmp_path, monkeypatch):
    """send_daily_report_notification no longer takes report_path - the
    report is sent as a PDF/Excel attachment instead (report_pdf_path/
    report_excel_path), never as a local path in the message text.
    """
    import inspect

    params = inspect.signature(service.send_daily_report_notification).parameters
    assert "report_path" not in params
    assert "report_pdf_path" in params
    assert "report_excel_path" in params


def test_telegram_failure_is_caught_and_does_not_raise(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    def failing_send(bot_token, chat_id, text):
        raise requests.ConnectionError("simulated network failure")

    monkeypatch.setattr(service, "send_telegram_message", failing_send)

    results = _call(tmp_path, config_path, env_path)

    assert len(results) == 1
    assert results[0].sent is False
    assert "simulated network failure" in results[0].reason


def test_attaches_pdf_and_excel_when_paths_given(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    monkeypatch.setattr(service, "send_telegram_message", lambda bt, cid, text: None)

    sent_documents = []
    monkeypatch.setattr(
        service, "send_telegram_document",
        lambda bt, cid, path, caption=None: sent_documents.append((path, caption)),
    )

    pdf_path = tmp_path / "report.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 fake")
    excel_path = tmp_path / "report.xlsx"
    excel_path.write_bytes(b"fake xlsx")

    results = _call(
        tmp_path, config_path, env_path, report_pdf_path=pdf_path, report_excel_path=excel_path
    )

    assert len(results) == 3  # 1 digest message + PDF + Excel
    assert all(r.sent for r in results)
    assert len(sent_documents) == 2
    assert sent_documents[0] == (pdf_path, "Executive Report (PDF)")
    assert sent_documents[1] == (excel_path, "Executive Report (Excel)")


def test_skips_missing_pdf_or_excel_paths(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    monkeypatch.setattr(service, "send_telegram_message", lambda bt, cid, text: None)
    monkeypatch.setattr(
        service, "send_telegram_document",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not be called")),
    )

    # neither file actually exists on disk
    results = _call(
        tmp_path, config_path, env_path,
        report_pdf_path=tmp_path / "missing.pdf", report_excel_path=None,
    )

    assert len(results) == 1  # just the digest message


def test_send_manual_review_alert_sends_formatted_message(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    captured = {}

    def fake_send(bot_token, chat_id, text):
        captured["text"] = text

    monkeypatch.setattr(service, "send_telegram_message", fake_send)

    dossier = _dossier("eperolehan:1", agency="Tourism Malaysia", winning_probability=93)
    result = service.send_manual_review_alert(dossier, config_path=config_path, env_path=env_path)

    assert result.sent is True
    assert "FAIS Tender Intelligence" in captured["text"]
    assert "Tourism Malaysia" in captured["text"]
    assert "93%" in captured["text"]


def test_send_manual_review_alert_disabled_does_not_send(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "send_telegram_message", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("should not be called")
    ))
    config_path = _write_config(tmp_path, enabled=False)

    result = service.send_manual_review_alert(
        _dossier("eperolehan:1"), config_path=config_path, env_path=tmp_path / "no.env"
    )

    assert result.sent is False
    assert "disabled" in result.reason.lower()


def test_send_manual_review_alerts_only_sends_for_high_scoring_tenders(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    sent = []
    monkeypatch.setattr(service, "send_telegram_message", lambda bt, cid, text: sent.append(text))

    high = _dossier("a", agency="High Agency", winning_probability=90)
    low = _dossier("b", agency="Low Agency", winning_probability=30)

    results = service.send_manual_review_alerts(
        [high, low],
        analyses_dir=tmp_path / "analyses",
        config_path=config_path,
        env_path=env_path,
    )

    assert len(results) == 1
    assert results[0].sent is True
    assert len(sent) == 1
    assert "High Agency" in sent[0]


def test_send_manual_review_alerts_skips_tenders_with_existing_analysis(tmp_path, monkeypatch):
    from fais_agent.manual_review import storage as manual_review_storage
    from fais_agent.manual_review.models import DocumentAnalysis

    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    sent = []
    monkeypatch.setattr(service, "send_telegram_message", lambda bt, cid, text: sent.append(text))

    analyses_dir = tmp_path / "analyses"
    already_handled = _dossier("eperolehan:1", agency="Already Handled", winning_probability=90)
    still_needed = _dossier("eperolehan:2", agency="Still Needed", winning_probability=90)

    manual_review_storage.save_analysis(
        DocumentAnalysis(
            tender_ref="eperolehan:1",
            source_id="eperolehan",
            title="x",
            pdf_path="x.pdf",
            extractable_text_found=True,
            text_length=10,
            found_mof_codes=[],
            found_capabilities=[],
            refined_match_probability=90,
            summary="x",
            checklist=already_handled.checklist,
            readiness=already_handled.readiness,
        ),
        analyses_dir,
    )

    results = service.send_manual_review_alerts(
        [already_handled, still_needed],
        analyses_dir=analyses_dir,
        config_path=config_path,
        env_path=env_path,
    )

    assert len(results) == 1
    assert len(sent) == 1
    assert "Still Needed" in sent[0]
    assert "Already Handled" not in sent[0]


def test_send_pipeline_status_notification_sends_success_message(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    captured = {}
    monkeypatch.setattr(
        service, "send_telegram_message", lambda bt, cid, text: captured.update(text=text)
    )

    result = service.send_pipeline_status_notification(
        success=True,
        run_at=datetime(2026, 7, 9, 9, 0),
        detail="All good.",
        config_path=config_path,
        env_path=env_path,
    )

    assert result.sent is True
    assert "SUCCESS" in captured["text"]
    assert "All good." in captured["text"]


def test_send_pipeline_status_notification_sends_failure_message(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    captured = {}
    monkeypatch.setattr(
        service, "send_telegram_message", lambda bt, cid, text: captured.update(text=text)
    )

    result = service.send_pipeline_status_notification(
        success=False,
        run_at=datetime(2026, 7, 9, 9, 0),
        detail="Error: tender site unreachable.",
        config_path=config_path,
        env_path=env_path,
    )

    assert result.sent is True
    assert "FAILED" in captured["text"]
    assert "tender site unreachable" in captured["text"]


def test_send_pipeline_status_notification_disabled_does_not_send(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "send_telegram_message", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("should not be called")
    ))
    config_path = _write_config(tmp_path, enabled=False)

    result = service.send_pipeline_status_notification(
        success=True,
        run_at=datetime(2026, 7, 9, 9, 0),
        detail="All good.",
        config_path=config_path,
        env_path=tmp_path / "no.env",
    )

    assert result.sent is False
    assert "disabled" in result.reason.lower()


def test_split_message_returns_single_chunk_when_under_limit():
    text = "short message"
    assert service._split_message(text) == [text]


def test_split_message_splits_at_paragraph_boundaries_when_over_limit():
    paragraphs = [f"paragraph {i} {'x' * 90}" for i in range(60)]
    text = "\n\n".join(paragraphs)  # ~6000 chars, over the limit

    chunks = service._split_message(text, max_length=1000)

    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk) <= 1000
    # every paragraph must survive intact and in order across the chunks
    for paragraph in paragraphs:
        assert paragraph in "\n\n".join(chunks)
    assert paragraphs[0] in chunks[0]
    assert paragraphs[-1] in chunks[-1]


def test_split_message_hard_wraps_a_single_paragraph_longer_than_limit():
    huge_paragraph = "y" * 5000
    chunks = service._split_message(huge_paragraph, max_length=1000)

    assert len(chunks) == 5
    assert all(len(c) <= 1000 for c in chunks)
    assert "".join(chunks) == huge_paragraph


def test_send_text_splits_long_message_into_multiple_telegram_sends(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    long_text = "\n\n".join(f"Section {i}: {'x' * 500}" for i in range(15))
    assert len(long_text) > service.TELEGRAM_HARD_MAX_MESSAGE_LENGTH

    sent_texts = []
    monkeypatch.setattr(service, "send_telegram_message", lambda bt, cid, text: sent_texts.append(text))
    monkeypatch.setattr(service.time, "sleep", lambda _: None)

    result = service._send_text(long_text, config_path, env_path)

    assert result.sent is True
    assert "parts" in result.reason
    assert len(sent_texts) > 1
    for i, part in enumerate(sent_texts, start=1):
        assert len(part) <= service.TELEGRAM_HARD_MAX_MESSAGE_LENGTH
        assert f"(Part {i}/{len(sent_texts)})" in part
