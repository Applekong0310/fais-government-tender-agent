from datetime import date
from pathlib import Path

import requests

from fais_agent.notifier import service

TODAY = date(2026, 7, 9)


def _write_config(tmp_path, enabled: bool):
    config_path = tmp_path / "notifications.yaml"
    config_path.write_text(f"telegram:\n  enabled: {str(enabled).lower()}\n", encoding="utf-8")
    return config_path


def _call(tmp_path, config_path, env_path):
    return service.send_daily_report_notification(
        report_date=TODAY,
        total_scanned=10,
        matched_count=2,
        high_priority_count=1,
        manual_review_count=3,
        top_scores=[],
        report_path=Path("reports/2026-07-09-executive-report.md"),
        config_path=config_path,
        env_path=env_path,
    )


def test_disabled_config_does_not_send(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "send_telegram_message", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("should not be called")
    ))
    config_path = _write_config(tmp_path, enabled=False)

    result = _call(tmp_path, config_path, tmp_path / "no.env")

    assert result.sent is False
    assert "disabled" in result.reason.lower()


def test_enabled_but_missing_secrets_does_not_send(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(service, "send_telegram_message", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("should not be called")
    ))
    config_path = _write_config(tmp_path, enabled=True)

    result = _call(tmp_path, config_path, tmp_path / "no.env")

    assert result.sent is False
    assert "missing" in result.reason.lower()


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

    result = _call(tmp_path, config_path, env_path)

    assert result.sent is True
    assert captured["bot_token"] == "abc"
    assert captured["chat_id"] == "123"
    assert "Tenders scanned: 10" in captured["text"]


def test_telegram_failure_is_caught_and_does_not_raise(tmp_path, monkeypatch):
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc\nTELEGRAM_CHAT_ID=123\n", encoding="utf-8")

    def failing_send(bot_token, chat_id, text):
        raise requests.ConnectionError("simulated network failure")

    monkeypatch.setattr(service, "send_telegram_message", failing_send)

    result = _call(tmp_path, config_path, env_path)

    assert result.sent is False
    assert "simulated network failure" in result.reason
