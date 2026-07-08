"""Telegram setup wizard: verifies the bot token and chat ID are actually
valid, then sends a real test message - meant to be run once by hand
(python run_test_telegram.py) before ever scheduling an automatic job, so
setup mistakes surface immediately instead of silently failing at 9am.

Deliberately ignores config/notifications.yaml's telegram.enabled flag -
that flag controls the *daily* pipeline, but this wizard's whole purpose is
to let you verify credentials before deciding to flip it on.
"""

from dataclasses import dataclass

from . import telegram_client
from .config import DEFAULT_ENV_PATH, DEFAULT_NOTIFICATIONS_CONFIG_PATH, load_telegram_config
from .formatter import build_test_message


@dataclass(frozen=True)
class WizardStep:
    name: str
    success: bool
    detail: str


@dataclass(frozen=True)
class WizardResult:
    steps: list[WizardStep]

    @property
    def success(self) -> bool:
        return bool(self.steps) and all(step.success for step in self.steps)


def run_setup_wizard(
    config_path=DEFAULT_NOTIFICATIONS_CONFIG_PATH,
    env_path=DEFAULT_ENV_PATH,
) -> WizardResult:
    """Runs each check in order, stopping at the first failure - there's no
    point verifying a chat ID with a bot token that's already known to be
    wrong. Every step records what happened and why, so the CLI can print a
    clear diagnosis instead of a raw stack trace.
    """
    steps: list[WizardStep] = []
    telegram_config = load_telegram_config(config_path, env_path)

    if not telegram_config.bot_token:
        steps.append(
            WizardStep(
                "Bot token present",
                False,
                "TELEGRAM_BOT_TOKEN is not set in .env. Copy .env.example to .env "
                "and fill it in with the token @BotFather gave you.",
            )
        )
        return WizardResult(steps)
    steps.append(WizardStep("Bot token present", True, "TELEGRAM_BOT_TOKEN found in .env."))

    if not telegram_config.chat_id:
        steps.append(
            WizardStep(
                "Chat ID present",
                False,
                "TELEGRAM_CHAT_ID is not set in .env. Message your bot once, then check "
                "https://api.telegram.org/bot<token>/getUpdates for your chat.id.",
            )
        )
        return WizardResult(steps)
    steps.append(WizardStep("Chat ID present", True, "TELEGRAM_CHAT_ID found in .env."))

    try:
        bot_info = telegram_client.get_me(telegram_config.bot_token)
    except Exception as exc:
        steps.append(
            WizardStep(
                "Verify bot token",
                False,
                f"Telegram rejected the bot token: {exc}. Double-check TELEGRAM_BOT_TOKEN "
                "against the value @BotFather gave you.",
            )
        )
        return WizardResult(steps)
    steps.append(
        WizardStep(
            "Verify bot token",
            True,
            f"Bot token is valid (bot: @{bot_info.get('username', 'unknown')}).",
        )
    )

    try:
        chat_info = telegram_client.get_chat(telegram_config.bot_token, telegram_config.chat_id)
    except Exception as exc:
        steps.append(
            WizardStep(
                "Verify chat ID",
                False,
                f"Telegram rejected the chat ID: {exc}. Make sure you've sent the bot at "
                "least one message, and that TELEGRAM_CHAT_ID matches the chat.id Telegram "
                "reports for it.",
            )
        )
        return WizardResult(steps)
    chat_label = (
        chat_info.get("username")
        or chat_info.get("title")
        or chat_info.get("first_name")
        or str(telegram_config.chat_id)
    )
    steps.append(WizardStep("Verify chat ID", True, f"Chat ID is valid (chat: {chat_label})."))

    try:
        telegram_client.send_telegram_message(
            telegram_config.bot_token, telegram_config.chat_id, build_test_message()
        )
    except Exception as exc:
        steps.append(
            WizardStep(
                "Send test message",
                False,
                f"Bot token and chat ID are both valid, but sending the test message "
                f"failed: {exc}",
            )
        )
        return WizardResult(steps)
    steps.append(WizardStep("Send test message", True, "Test message sent successfully."))

    return WizardResult(steps)
