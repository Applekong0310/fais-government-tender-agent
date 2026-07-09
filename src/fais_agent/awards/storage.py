"""Reads award result data from data/awards/awards.json.

This is deliberately read-only: nothing in this project currently writes
this file. The Award Result Agent (Module 1 - searching public sources for
award result pages and populating this file) has not been built yet - that
is separate, larger work, explicitly deferred so it can be built and
verified on its own rather than rushed alongside the Telegram report
upgrade. Until then, load_awards() always returns [] (a missing or empty
file is not an error), so every consumer of this data (e.g. the "Recent
Award Intelligence" report/Telegram section) degrades gracefully to "no
award data available yet" instead of crashing or guessing.
"""

import json
from pathlib import Path

from .models import AwardResult

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_AWARDS_PATH = PROJECT_ROOT / "data" / "awards" / "awards.json"


def load_awards(awards_path: Path = DEFAULT_AWARDS_PATH) -> list[AwardResult]:
    if not awards_path.exists():
        return []
    with awards_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return [AwardResult.from_dict(item) for item in raw]
