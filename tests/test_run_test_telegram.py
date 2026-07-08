"""Smoke tests for the run_test_telegram.py CLI entry point.

Loaded directly from its file path (it lives at the project root, not
under src/, since it's a standalone script meant to be run as
`python run_test_telegram.py`) so we can monkeypatch run_setup_wizard and
avoid any real network calls.
"""

import importlib.util
from pathlib import Path

from fais_agent.notifier.wizard import WizardResult, WizardStep

MODULE_PATH = Path(__file__).resolve().parents[1] / "run_test_telegram.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("run_test_telegram", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_main_returns_zero_and_prints_ok_on_full_success(monkeypatch, capsys):
    module = _load_module()
    fake_result = WizardResult(
        steps=[
            WizardStep("Bot token present", True, "found"),
            WizardStep("Chat ID present", True, "found"),
            WizardStep("Verify bot token", True, "valid"),
            WizardStep("Verify chat ID", True, "valid"),
            WizardStep("Send test message", True, "sent"),
        ]
    )
    monkeypatch.setattr(module, "run_setup_wizard", lambda: fake_result)

    exit_code = module.main()
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "[OK] Bot token present: found" in captured.out
    assert "[OK] Send test message: sent" in captured.out
    assert "fully configured and working" in captured.out


def test_main_returns_nonzero_and_prints_fail_reason_on_failure(monkeypatch, capsys):
    module = _load_module()
    fake_result = WizardResult(
        steps=[
            WizardStep(
                "Bot token present",
                False,
                "TELEGRAM_BOT_TOKEN is not set in .env.",
            )
        ]
    )
    monkeypatch.setattr(module, "run_setup_wizard", lambda: fake_result)

    exit_code = module.main()
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "[FAIL] Bot token present: TELEGRAM_BOT_TOKEN is not set in .env." in captured.out
    assert "NOT complete" in captured.out
