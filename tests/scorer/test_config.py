from fais_agent.scorer.config import load_agency_preferences


def test_load_agency_preferences_from_fake_dir(tmp_path):
    (tmp_path / "agency_preferences.yaml").write_text(
        """
preferred_agencies:
  - Ministry Of Good Payers
avoid_agencies:
  - Ministry Of Slow Payers
""",
        encoding="utf-8",
    )
    prefs = load_agency_preferences(tmp_path)
    assert prefs.preferred_agencies == ["MINISTRY OF GOOD PAYERS"]
    assert prefs.avoid_agencies == ["MINISTRY OF SLOW PAYERS"]


def test_load_agency_preferences_missing_file_returns_empty(tmp_path):
    prefs = load_agency_preferences(tmp_path)
    assert prefs.preferred_agencies == []
    assert prefs.avoid_agencies == []


def test_real_agency_preferences_load_without_error():
    prefs = load_agency_preferences()
    assert isinstance(prefs.preferred_agencies, list)
    assert isinstance(prefs.avoid_agencies, list)
