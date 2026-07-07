import pytest

from fais_agent.monitor.sources import load_tender_sources


@pytest.fixture
def fake_config_dir(tmp_path):
    (tmp_path / "tender_sources.yaml").write_text(
        """
sources:
  - id: test_source
    name: "Test Source"
    url: "https://example.com/tenders"
    parser: eperolehan_notice_board
""",
        encoding="utf-8",
    )
    return tmp_path


def test_load_tender_sources(fake_config_dir):
    sources = load_tender_sources(fake_config_dir)
    assert len(sources) == 1
    assert sources[0].id == "test_source"
    assert sources[0].enabled is True
    assert sources[0].max_pages == 1


def test_real_tender_sources_load_and_are_unique():
    sources = load_tender_sources()
    assert len(sources) == 2
    ids = [s.id for s in sources]
    assert len(ids) == len(set(ids))
    assert {"eperolehan", "myprocurement"} == set(ids)


def test_real_myprocurement_source_has_api_url():
    sources = {s.id: s for s in load_tender_sources()}
    assert sources["myprocurement"].api_url == (
        "https://myprocurement.treasury.gov.my/procurements/fetch"
    )


def test_missing_tender_sources_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_tender_sources(tmp_path)
