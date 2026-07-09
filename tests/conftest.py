import pytest


@pytest.fixture(autouse=True)
def _clean_telegram_env(monkeypatch):
    """Project-wide safety net: load_telegram_config() calls load_dotenv(),
    which writes straight into the real os.environ - not something
    monkeypatch.setenv tracks on its own, so a leftover TELEGRAM_BOT_TOKEN/
    TELEGRAM_CHAT_ID from one test (or from the real .env, if a test forgets
    to override telegram_env_path) can otherwise leak into the next test.

    This does not, by itself, stop a test from reading the real
    config/notifications.yaml or .env if it forgets to override
    telegram_config_path/telegram_env_path - every test that calls
    generate_daily_report()/send_daily_report_notification() must still pass
    tmp_path-based paths for those, the same as every other side-effecting
    path parameter.
    """
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
