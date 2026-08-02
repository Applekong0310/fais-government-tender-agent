from dataclasses import dataclass

from fais_agent.intelligence.competitor_intelligence import (
    CompetitorIntelligence,
    estimate_competition,
    load_competitor_intelligence,
)

EMPTY_INTEL = CompetitorIntelligence(
    known_competitors=[], low_competition_mof_codes=[], high_competition_mof_codes=[]
)


@dataclass(frozen=True)
class FakeMatch:
    agency: str
    matched_mof_codes: list


def test_load_competitor_intelligence_from_fake_dir(tmp_path):
    (tmp_path / "competitor_intelligence.yaml").write_text(
        """
known_competitors:
  - name: "XYZ Events Sdn Bhd"
    mof_codes: ["221305"]
    agencies_observed: ["Ministry Of Tourism"]
low_competition_mof_codes: ["221302"]
high_competition_mof_codes: ["221305"]
""",
        encoding="utf-8",
    )
    intel = load_competitor_intelligence(tmp_path)
    assert intel.known_competitors[0]["name"] == "XYZ Events Sdn Bhd"
    assert intel.low_competition_mof_codes == ["221302"]
    assert intel.high_competition_mof_codes == ["221305"]


def test_load_competitor_intelligence_missing_file_returns_empty(tmp_path):
    intel = load_competitor_intelligence(tmp_path)
    assert intel.known_competitors == []
    assert intel.low_competition_mof_codes == []
    assert intel.high_competition_mof_codes == []


def test_curated_low_competition_mof_code_scores_high():
    intel = CompetitorIntelligence(
        known_competitors=[], low_competition_mof_codes=["221302"], high_competition_mof_codes=[]
    )
    match = FakeMatch(agency="Agency X", matched_mof_codes=["221302"])

    score, note = estimate_competition(match, None, intel)

    assert score == 80
    assert "low-competition" in note.lower()


def test_curated_high_competition_mof_code_scores_low():
    intel = CompetitorIntelligence(
        known_competitors=[], low_competition_mof_codes=[], high_competition_mof_codes=["221305"]
    )
    match = FakeMatch(agency="Agency X", matched_mof_codes=["221305"])

    score, note = estimate_competition(match, None, intel)

    assert score == 20
    assert "high-competition" in note.lower()


def test_known_competitor_by_mof_code_is_named_in_note():
    intel = CompetitorIntelligence(
        known_competitors=[{"name": "XYZ Events Sdn Bhd", "mof_codes": ["221305"], "agencies_observed": []}],
        low_competition_mof_codes=[],
        high_competition_mof_codes=[],
    )
    match = FakeMatch(agency="Agency X", matched_mof_codes=["221305"])

    score, note = estimate_competition(match, None, intel)

    assert score == 40
    assert "XYZ Events Sdn Bhd" in note


def test_heuristic_high_value_tender_scores_lower_competition_favourability():
    match = FakeMatch(agency="Agency X", matched_mof_codes=["221305"])
    score, note = estimate_competition(match, 500_000.0, EMPTY_INTEL)

    assert score == 35
    assert "heuristic" in note.lower()


def test_heuristic_low_value_tender_scores_higher_competition_favourability():
    match = FakeMatch(agency="Agency X", matched_mof_codes=["221305"])
    score, note = estimate_competition(match, 5_000.0, EMPTY_INTEL)

    assert score == 65
    assert "heuristic" in note.lower()


def test_no_data_at_all_is_honestly_neutral():
    match = FakeMatch(agency="Agency X", matched_mof_codes=["221305"])
    score, note = estimate_competition(match, None, EMPTY_INTEL)

    assert score == 50
    assert "not available" in note.lower()
