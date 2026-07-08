from fais_agent.notifier import telegram_client, wizard
from fais_agent.notifier.telegram_client import TelegramAPIError


def _config_files(tmp_path, bot_token=None, chat_id=None):
    config_path = tmp_path / "notifications.yaml"
    config_path.write_text("telegram:\n  enabled: false\n", encoding="utf-8")

    env_path = tmp_path / ".env"
    lines = []
    if bot_token is not None:
        lines.append(f"TELEGRAM_BOT_TOKEN={bot_token}")
    if chat_id is not None:
        lines.append(f"TELEGRAM_CHAT_ID={chat_id}")
    env_path.write_text("\n".join(lines), encoding="utf-8")

    return config_path, env_path


def test_missing_bot_token_stops_at_first_step(tmp_path):
    config_path, env_path = _config_files(tmp_path, bot_token=None, chat_id="999")

    result = wizard.run_setup_wizard(config_path=config_path, env_path=env_path)

    assert result.success is False
    assert len(result.steps) == 1
    assert result.steps[0].name == "Bot token present"
    assert "TELEGRAM_BOT_TOKEN" in result.steps[0].detail


def test_missing_chat_id_stops_after_token_check(tmp_path):
    config_path, env_path = _config_files(tmp_path, bot_token="abc", chat_id=None)

    result = wizard.run_setup_wizard(config_path=config_path, env_path=env_path)

    assert result.success is False
    assert [s.name for s in result.steps] == ["Bot token present", "Chat ID present"]
    assert result.steps[1].success is False


def test_invalid_bot_token_stops_before_verifying_chat(tmp_path, monkeypatch):
    config_path, env_path = _config_files(tmp_path, bot_token="bad", chat_id="999")
    monkeypatch.setattr(
        telegram_client, "get_me", lambda token: (_ for _ in ()).throw(TelegramAPIError("Unauthorized"))
    )

    result = wizard.run_setup_wizard(config_path=config_path, env_path=env_path)

    assert result.success is False
    names = [s.name for s in result.steps]
    assert names == ["Bot token present", "Chat ID present", "Verify bot token"]
    assert "Unauthorized" in result.steps[-1].detail


def test_invalid_chat_id_stops_before_sending(tmp_path, monkeypatch):
    config_path, env_path = _config_files(tmp_path, bot_token="abc", chat_id="bad")
    monkeypatch.setattr(telegram_client, "get_me", lambda token: {"username": "fais_bot"})
    monkeypatch.setattr(
        telegram_client,
        "get_chat",
        lambda token, chat_id: (_ for _ in ()).throw(TelegramAPIError("Bad Request: chat not found")),
    )

    result = wizard.run_setup_wizard(config_path=config_path, env_path=env_path)

    assert result.success is False
    names = [s.name for s in result.steps]
    assert names == ["Bot token present", "Chat ID present", "Verify bot token", "Verify chat ID"]
    assert "chat not found" in result.steps[-1].detail


def test_send_failure_reported_after_valid_token_and_chat(tmp_path, monkeypatch):
    config_path, env_path = _config_files(tmp_path, bot_token="abc", chat_id="999")
    monkeypatch.setattr(telegram_client, "get_me", lambda token: {"username": "fais_bot"})
    monkeypatch.setattr(telegram_client, "get_chat", lambda token, chat_id: {"first_name": "Apple"})
    monkeypatch.setattr(
        telegram_client,
        "send_telegram_message",
        lambda token, chat_id, text: (_ for _ in ()).throw(TelegramAPIError("Forbidden: bot was blocked")),
    )

    result = wizard.run_setup_wizard(config_path=config_path, env_path=env_path)

    assert result.success is False
    assert result.steps[-1].name == "Send test message"
    assert "blocked" in result.steps[-1].detail


def test_full_success_sends_test_message(tmp_path, monkeypatch):
    config_path, env_path = _config_files(tmp_path, bot_token="abc", chat_id="999")
    monkeypatch.setattr(telegram_client, "get_me", lambda token: {"username": "fais_bot"})
    monkeypatch.setattr(telegram_client, "get_chat", lambda token, chat_id: {"first_name": "Apple"})

    captured = {}

    def fake_send(token, chat_id, text):
        captured["token"] = token
        captured["chat_id"] = chat_id
        captured["text"] = text
        return {"message_id": 1}

    monkeypatch.setattr(telegram_client, "send_telegram_message", fake_send)

    result = wizard.run_setup_wizard(config_path=config_path, env_path=env_path)

    assert result.success is True
    assert [s.name for s in result.steps] == [
        "Bot token present",
        "Chat ID present",
        "Verify bot token",
        "Verify chat ID",
        "Send test message",
    ]
    assert all(step.success for step in result.steps)
    assert captured["token"] == "abc"
    assert captured["chat_id"] == "999"
    assert "FAIS Government Intelligence" in captured["text"]
    assert "Ready for production." in captured["text"]
