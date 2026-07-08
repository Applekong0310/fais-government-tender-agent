import pytest


@pytest.fixture(autouse=True)
def _clean_telegram_env(monkeypatch):
    """load_telegram_config() calls load_dotenv(), which writes straight
    into the real os.environ - not something monkeypatch.setenv tracks on
    its own. Without this, one test's .env leaks TELEGRAM_BOT_TOKEN/
    TELEGRAM_CHAT_ID into every test that runs after it.
    """
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
