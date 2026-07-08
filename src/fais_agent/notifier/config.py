"""Loads Telegram notification settings: the enable/disable flag from
config/notifications.yaml, and the secret bot token/chat ID from .env -
never hardcoded, never committed.
"""

import os
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_NOTIFICATIONS_CONFIG_PATH = PROJECT_ROOT / "config" / "notifications.yaml"
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"


@dataclass(frozen=True)
class TelegramConfig:
    enabled: bool
    bot_token: str | None
    chat_id: str | None

    @property
    def is_usable(self) -> bool:
        return self.enabled and bool(self.bot_token) and bool(self.chat_id)


def load_telegram_config(
    config_path: Path = DEFAULT_NOTIFICATIONS_CONFIG_PATH,
    env_path: Path = DEFAULT_ENV_PATH,
) -> TelegramConfig:
    """Reads the enabled/disabled flag from YAML and the secrets from .env
    (via environment variables, so a real env var always wins over .env).
    """
    load_dotenv(env_path, override=False)

    enabled = False
    if config_path.exists():
        with config_path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        enabled = bool((data.get("telegram") or {}).get("enabled", False))

    return TelegramConfig(
        enabled=enabled,
        bot_token=os.environ.get("TELEGRAM_BOT_TOKEN") or None,
        chat_id=os.environ.get("TELEGRAM_CHAT_ID") or None,
    )
