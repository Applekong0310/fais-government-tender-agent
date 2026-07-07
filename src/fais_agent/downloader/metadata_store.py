"""Persists a DownloadRecord for every tender we've processed, per source.

This is what lets the downloader avoid duplicate downloads: before fetching
anything, we check whether this tender_ref already has a successful record.
"""

import json
from pathlib import Path

from .models import DownloadRecord

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_METADATA_DIR = PROJECT_ROOT / "data" / "processed" / "downloads"


def _metadata_path(source_id: str, metadata_dir: Path) -> Path:
    return metadata_dir / f"{source_id}.json"


def load_records(
    source_id: str, metadata_dir: Path = DEFAULT_METADATA_DIR
) -> dict[str, DownloadRecord]:
    path = _metadata_path(source_id, metadata_dir)
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return {tender_ref: DownloadRecord.from_dict(data) for tender_ref, data in raw.items()}


def save_records(
    source_id: str,
    records: dict[str, DownloadRecord],
    metadata_dir: Path = DEFAULT_METADATA_DIR,
) -> None:
    metadata_dir.mkdir(parents=True, exist_ok=True)
    path = _metadata_path(source_id, metadata_dir)
    serializable = {ref: record.to_dict() for ref, record in records.items()}
    with path.open("w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2, ensure_ascii=False)


def upsert_record(
    source_id: str, record: DownloadRecord, metadata_dir: Path = DEFAULT_METADATA_DIR
) -> None:
    records = load_records(source_id, metadata_dir)
    records[record.tender_ref] = record
    save_records(source_id, records, metadata_dir)
