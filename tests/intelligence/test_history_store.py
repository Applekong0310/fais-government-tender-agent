from dataclasses import dataclass
from datetime import date

from fais_agent.intelligence.history_store import (
    HistoricalTenderRecord,
    append_new_records,
    load_history,
)


@dataclass(frozen=True)
class FakeScore:
    """Mirrors just the OpportunityScore fields history_store.py actually
    reads - history_store never imports scorer.models at runtime (only
    under TYPE_CHECKING), so it works against anything with these
    attributes.
    """

    tender_ref: str
    source_id: str = "myprocurement"
    title: str = "Sample tender"
    agency: str = "Sample Agency"
    match_type: str = "exact_mof_code"
    matched_mof_code: str | None = "221305"
    matched_mof_codes: list | None = None
    category: str | None = "Perkhidmatan"
    closing_date: str | None = "20/08/2026"
    estimated_value_numeric: float | None = 50000.0
    opportunity_score: int = 85
    tier_label: str = "MUST BID"

    def __post_init__(self):
        if self.matched_mof_codes is None:
            object.__setattr__(self, "matched_mof_codes", ["221305"])


def test_load_history_missing_file_returns_empty(tmp_path):
    assert load_history(tmp_path / "does_not_exist.jsonl") == []


def test_append_new_records_writes_and_round_trips(tmp_path):
    path = tmp_path / "history.jsonl"
    scores = [FakeScore(tender_ref="myprocurement:1"), FakeScore(tender_ref="myprocurement:2")]

    written = append_new_records(scores, date(2026, 8, 2), path)

    assert written == 2
    history = load_history(path)
    assert len(history) == 2
    assert {r.tender_ref for r in history} == {"myprocurement:1", "myprocurement:2"}
    assert history[0].recorded_date == "2026-08-02"
    assert isinstance(history[0], HistoricalTenderRecord)


def test_append_new_records_skips_already_seen_tender_refs(tmp_path):
    path = tmp_path / "history.jsonl"
    append_new_records([FakeScore(tender_ref="myprocurement:1")], date(2026, 8, 2), path)

    # Same tender still open on a later run - must NOT be re-appended.
    written_again = append_new_records([FakeScore(tender_ref="myprocurement:1")], date(2026, 8, 3), path)

    assert written_again == 0
    assert len(load_history(path)) == 1


def test_append_new_records_only_appends_genuinely_new_ones(tmp_path):
    path = tmp_path / "history.jsonl"
    append_new_records([FakeScore(tender_ref="myprocurement:1")], date(2026, 8, 2), path)

    written = append_new_records(
        [FakeScore(tender_ref="myprocurement:1"), FakeScore(tender_ref="myprocurement:2")],
        date(2026, 8, 3),
        path,
    )

    assert written == 1
    history = load_history(path)
    assert {r.tender_ref for r in history} == {"myprocurement:1", "myprocurement:2"}


def test_append_new_records_with_no_new_scores_returns_zero(tmp_path):
    path = tmp_path / "history.jsonl"
    assert append_new_records([], date(2026, 8, 2), path) == 0
    assert not path.exists()
