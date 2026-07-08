from fais_agent.notifier.config import load_telegram_config


def _write_config(tmp_path, enabled: bool):
    config_path = tmp_path / "notifications.yaml"
    config_path.write_text(f"telegram:\n  enabled: {str(enabled).lower()}\n", encoding="utf-8")
    return config_path


def test_disabled_by_default_when_config_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)

    config = load_telegram_config(
        config_path=tmp_path / "does_not_exist.yaml", env_path=tmp_path / "does_not_exist.env"
    )

    assert config.enabled is False
    assert config.bot_token is None
    assert config.chat_id is None
    assert config.is_usable is False


def test_enabled_flag_read_from_yaml(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    config_path = _write_config(tmp_path, enabled=True)

    config = load_telegram_config(config_path=config_path, env_path=tmp_path / "no.env")

    assert config.enabled is True
    assert config.is_usable is False  # no secrets yet


def test_secrets_loaded_from_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=abc123\nTELEGRAM_CHAT_ID=999\n", encoding="utf-8")

    config = load_telegram_config(config_path=config_path, env_path=env_path)

    assert config.bot_token == "abc123"
    assert config.chat_id == "999"
    assert config.is_usable is True


def test_real_environment_variable_takes_priority_over_env_file(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "real-token")
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    config_path = _write_config(tmp_path, enabled=True)
    env_path = tmp_path / ".env"
    env_path.write_text("TELEGRAM_BOT_TOKEN=file-token\nTELEGRAM_CHAT_ID=999\n", encoding="utf-8")

    config = load_telegram_config(config_path=config_path, env_path=env_path)

    assert config.bot_token == "real-token"
