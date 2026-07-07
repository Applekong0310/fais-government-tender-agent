"""Saves and loads opportunity scoring results to/from data/scored_opportunities.json."""

import json
from pathlib import Path

from .models import OpportunityScore

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "scored_opportunities.json"


def save_scores(
    scores: list[OpportunityScore], output_path: Path = DEFAULT_OUTPUT_PATH
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    serializable = [score.to_dict() for score in scores]
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2, ensure_ascii=False)


def load_scores(output_path: Path = DEFAULT_OUTPUT_PATH) -> list[OpportunityScore]:
    if not output_path.exists():
        return []
    with output_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return [OpportunityScore.from_dict(item) for item in raw]
