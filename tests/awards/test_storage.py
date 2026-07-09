import json

from fais_agent.awards.models import AwardResult
from fais_agent.awards.storage import load_awards


def _award(**overrides):
    defaults = dict(
        agency="Tourism Malaysia",
        tender_title="International Roadshow 2026",
        winner_company="Example Sdn Bhd",
        award_amount="RM 250,000.00",
        award_date="01/07/2026",
        source_url="https://myprocurement.treasury.gov.my/keputusan/tender/123",
        linked_tender_ref="eperolehan:abc",
    )
    defaults.update(overrides)
    return AwardResult(**defaults)


def test_load_awards_returns_empty_list_when_file_missing(tmp_path):
    assert load_awards(tmp_path / "does_not_exist.json") == []


def test_load_awards_reads_real_file(tmp_path):
    path = tmp_path / "awards.json"
    award = _award()
    path.write_text(json.dumps([award.to_dict()]), encoding="utf-8")

    loaded = load_awards(path)

    assert loaded == [award]


def test_award_result_round_trips_through_to_dict_from_dict():
    award = _award()
    assert AwardResult.from_dict(award.to_dict()) == award


def test_linked_tender_ref_defaults_to_none():
    award = AwardResult(
        agency="A",
        tender_title="T",
        winner_company="W",
        award_amount=None,
        award_date=None,
        source_url="https://example.com",
    )
    assert award.linked_tender_ref is None
