from pathlib import Path

from fais_agent.monitor.parsers.myprocurement import parse_myprocurement

FIXTURE = Path(__file__).parent / "fixtures" / "myprocurement_fragment_sample.html"


def test_parse_myprocurement_extracts_cards():
    html = FIXTURE.read_text(encoding="utf-8")
    listings = parse_myprocurement(html, source_id="myprocurement")

    assert len(listings) == 2

    first = listings[0]
    assert first.source_id == "myprocurement"
    assert first.tender_ref == "myprocurement:QT260000000013457"
    assert "STOKING HIJAU" in first.title
    assert first.agency == "KEMENTERIAN PERTAHANAN"
    assert first.mof_code == "020899"
    assert first.advertised_date == "07/07/2026"
    assert first.closing_date == "30/07/2026"
    assert first.detail_url.startswith(
        "https://myprocurement.treasury.gov.my/advertisements/tender/"
    )
    assert first.internal_id == 789698
    assert first.category == "Bekalan"

    second = listings[1]
    assert second.tender_ref == "myprocurement:QT260000000001097"
    assert second.mof_code == "030101"
    assert second.agency == "JABATAN KESIHATAN NEGERI SABAH"
    assert second.internal_id == 789682
    assert second.category == "Bekalan"


def test_parse_myprocurement_no_cards_returns_empty_list():
    assert parse_myprocurement("<div>nothing here</div>") == []
