"""Smoke tests for the run_daily.py CLI entry point (the scheduled 9am job).

Loaded directly from its file path (it lives at the project root, not
under src/, since it's a standalone script meant to be run as
`python run_daily.py`), same pattern as test_run_test_telegram.py, so we
can monkeypatch generate_daily_report and avoid any real network calls or
writes outside tmp_path.
"""

import importlib.util
import logging
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "run_daily.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("run_daily", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_main_returns_zero_and_logs_success(tmp_path, monkeypatch):
    module = _load_module()
    fake_report_path = tmp_path / "reports" / "2026-07-09-executive-report.md"
    monkeypatch.setattr(module, "generate_daily_report", lambda: fake_report_path)

    log_path = tmp_path / "logs" / "daily_run.log"
    exit_code = module.main(log_path=log_path)

    assert exit_code == 0
    assert log_path.exists()
    content = log_path.read_text(encoding="utf-8")
    assert "Daily run starting" in content
    assert "Daily run complete" in content
    assert str(fake_report_path) in content


def test_main_returns_nonzero_and_logs_failure_without_crashing(tmp_path, monkeypatch):
    module = _load_module()

    def boom():
        raise RuntimeError("tender site unreachable")

    monkeypatch.setattr(module, "generate_daily_report", boom)

    log_path = tmp_path / "logs" / "daily_run.log"
    exit_code = module.main(log_path=log_path)

    assert exit_code == 1
    content = log_path.read_text(encoding="utf-8")
    assert "Daily pipeline run FAILED" in content
    assert "RuntimeError" in content
    assert "tender site unreachable" in content


def test_main_creates_missing_logs_directory(tmp_path, monkeypatch):
    module = _load_module()
    monkeypatch.setattr(module, "generate_daily_report", lambda: tmp_path / "report.md")

    log_path = tmp_path / "nested" / "logs" / "daily_run.log"
    assert not log_path.parent.exists()

    exit_code = module.main(log_path=log_path)

    assert exit_code == 0
    assert log_path.exists()


def test_repeated_runs_do_not_duplicate_log_handlers(tmp_path, monkeypatch):
    """Reconfiguring logging on every call must not leak file handles or
    duplicate every log line on the next run (a scheduled task only calls
    main() once per process, but tests and any future long-running use of
    this module should still behave correctly).
    """
    module = _load_module()
    monkeypatch.setattr(module, "generate_daily_report", lambda: tmp_path / "report.md")

    log_path_a = tmp_path / "run_a.log"
    log_path_b = tmp_path / "run_b.log"

    module.main(log_path=log_path_a)
    handlers_after_first_run = len(logging.getLogger("fais_agent").handlers)

    module.main(log_path=log_path_b)
    handlers_after_second_run = len(logging.getLogger("fais_agent").handlers)

    assert handlers_after_first_run == 2
    assert handlers_after_second_run == 2

    # the second run's log should not contain messages meant for the first log file
    content_b = log_path_b.read_text(encoding="utf-8")
    assert content_b.count("Daily run starting") == 1
