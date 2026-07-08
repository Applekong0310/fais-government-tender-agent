"""Telegram setup wizard CLI.

Run this BEFORE scheduling any automatic report/notification job, to
confirm TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID (in .env) actually work:
verifies the bot token, verifies the chat ID, then sends a real test
message so you can see it land in Telegram.

Usage:
    python run_test_telegram.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from fais_agent.notifier.wizard import run_setup_wizard  # noqa: E402


def main() -> int:
    result = run_setup_wizard()

    for step in result.steps:
        mark = "OK" if step.success else "FAIL"
        print(f"[{mark}] {step.name}: {step.detail}")

    print()
    if result.success:
        print("Telegram is fully configured and working - check your Telegram chat for the test message.")
        return 0

    print("Telegram setup is NOT complete - see the FAIL line above for why, then try again.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
