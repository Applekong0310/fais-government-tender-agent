"""Append-only historical archive of scored tenders - the substrate for
Factor 5 (Agency Purchasing Behaviour) and Factor 6 (Similar Historical
Tender Pattern). Nothing else in this project persists across daily runs:
data/matched_tenders.json and data/scored_opportunities.json are fully
overwritten every run by design (see matcher/storage.py, scorer/storage.py
docstrings). This file is the one place genuine day-over-day intelligence
can accumulate.

Write policy: a record is appended for a given tender_ref only the FIRST
time it is ever seen, not on every run. The daily pipeline re-scores every
currently-listed tender every run, so a tender open for 20 days would
otherwise write 20 near-duplicate lines and silently inflate observation
counts for its agency/MOF-code pair - exactly the kind of fabricated
signal this project's intelligence layer is designed never to produce.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..scorer.models import OpportunityScore

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_HISTORY_PATH = PROJECT_ROOT / "data" / "history" / "tender_history.jsonl"


@dataclass(frozen=True)
class HistoricalTenderRecord:
    """One durable record of a tender we scored, kept forever (unlike the
    disposable daily snapshot files) so agency/pattern intelligence can be
    built from real accumulated observations.
    """

    recorded_date: str
    tender_ref: str
    source_id: str
    title: str
    agency: str
    match_type: str
    matched_mof_code: str | None
    matched_mof_codes: list[str]
    category: str | None
    closing_date: str | None
    estimated_value_numeric: float | None
    opportunity_score: int
    tier_label: str

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "HistoricalTenderRecord":
        return HistoricalTenderRecord(**data)


def load_history(path: Path = DEFAULT_HISTORY_PATH) -> list[HistoricalTenderRecord]:
    if not path.exists():
        return []

    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            records.append(HistoricalTenderRecord.from_dict(json.loads(line)))
    return records


def _record_from_score(score: "OpportunityScore", recorded_date: date) -> HistoricalTenderRecord:
    return HistoricalTenderRecord(
        recorded_date=recorded_date.isoformat(),
        tender_ref=score.tender_ref,
        source_id=score.source_id,
        title=score.title,
        agency=score.agency,
        match_type=score.match_type,
        matched_mof_code=score.matched_mof_code,
        matched_mof_codes=score.matched_mof_codes,
        category=score.category,
        closing_date=score.closing_date,
        estimated_value_numeric=score.estimated_value_numeric,
        opportunity_score=score.opportunity_score,
        tier_label=score.tier_label,
    )


def append_new_records(
    scores: list["OpportunityScore"],
    recorded_date: date,
    path: Path = DEFAULT_HISTORY_PATH,
) -> int:
    """Appends one record per tender_ref not already on file. Returns the
    number of records actually appended (0 is normal on a day with no new
    tenders - not an error).
    """
    already_seen = {record.tender_ref for record in load_history(path)}
    new_scores = [score for score in scores if score.tender_ref not in already_seen]

    if not new_scores:
        return 0

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for score in new_scores:
            record = _record_from_score(score, recorded_date)
            f.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")

    return len(new_scores)
