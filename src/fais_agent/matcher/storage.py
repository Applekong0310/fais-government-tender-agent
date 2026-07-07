"""Saves and loads matching results to/from data/matched_tenders.json."""

import json
from pathlib import Path

from .models import TenderMatch

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "matched_tenders.json"


def save_matches(matches: list[TenderMatch], output_path: Path = DEFAULT_OUTPUT_PATH) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    serializable = [match.to_dict() for match in matches]
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2, ensure_ascii=False)


def load_matches(output_path: Path = DEFAULT_OUTPUT_PATH) -> list[TenderMatch]:
    if not output_path.exists():
        return []
    with output_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return [TenderMatch.from_dict(item) for item in raw]
