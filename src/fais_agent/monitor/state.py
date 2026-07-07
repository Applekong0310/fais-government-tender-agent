"""Tracks which tender_ref values have already been seen, per source.

This is what lets the monitor report only NEW postings on each run instead
of the same listings every time.
"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_STATE_DIR = PROJECT_ROOT / "data" / "processed" / "seen_tenders"


def _state_path(source_id: str, state_dir: Path) -> Path:
    return state_dir / f"{source_id}.json"


def load_seen_refs(source_id: str, state_dir: Path = DEFAULT_STATE_DIR) -> set[str]:
    path = _state_path(source_id, state_dir)
    if not path.exists():
        return set()
    with path.open("r", encoding="utf-8") as f:
        return set(json.load(f))


def save_seen_refs(source_id: str, refs: set[str], state_dir: Path = DEFAULT_STATE_DIR) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    path = _state_path(source_id, state_dir)
    with path.open("w", encoding="utf-8") as f:
        json.dump(sorted(refs), f, indent=2, ensure_ascii=False)
