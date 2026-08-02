"""Factor 7 (Estimated Competition) - loads the manually-curated
config/competitor_intelligence.yaml and, failing that, falls back to an
honestly-labeled heuristic. No Competitor Intelligence Agent exists yet
(it depends on the not-yet-built Award Result Agent - see README
"Status"), so this module NEVER invents a competitor name or win-rate
that isn't actually in the YAML file.

Score convention matches every other scoring factor: higher = more
favourable for FAIS, i.e. higher score = LESS estimated competition.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from ..matcher.models import TenderMatch

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "config"

LOW_COMPETITION_SCORE = 80
HIGH_COMPETITION_SCORE = 20
KNOWN_COMPETITOR_SCORE = 40
HEURISTIC_LOW_COMPETITION_SCORE = 65
HEURISTIC_HIGH_COMPETITION_SCORE = 35
NEUTRAL_SCORE = 50

# Heuristic-only thresholds: bigger, higher-profile tenders typically draw
# more competing bidders; small ones typically draw fewer. This is a
# generic procurement heuristic, not real competitor data - always labelled
# as such in the returned note.
HEURISTIC_HIGH_VALUE_THRESHOLD = 200_000
HEURISTIC_LOW_VALUE_THRESHOLD = 20_000

NOT_AVAILABLE_NOTE = (
    "Not available - no competitor intelligence data has been collected yet "
    "(depends on the not-yet-built Competitor Intelligence Agent), and no "
    "entries in config/competitor_intelligence.yaml apply to this tender."
)


@dataclass(frozen=True)
class CompetitorIntelligence:
    known_competitors: list[dict]
    low_competition_mof_codes: list[str]
    high_competition_mof_codes: list[str]


def load_competitor_intelligence(config_dir: Path = DEFAULT_CONFIG_DIR) -> CompetitorIntelligence:
    path = config_dir / "competitor_intelligence.yaml"
    if not path.exists():
        return CompetitorIntelligence(
            known_competitors=[], low_competition_mof_codes=[], high_competition_mof_codes=[]
        )

    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    return CompetitorIntelligence(
        known_competitors=list(data.get("known_competitors") or []),
        low_competition_mof_codes=[str(c) for c in (data.get("low_competition_mof_codes") or [])],
        high_competition_mof_codes=[str(c) for c in (data.get("high_competition_mof_codes") or [])],
    )


def estimate_competition(
    match: "TenderMatch",
    estimated_value_numeric: float | None,
    competitor_intel: CompetitorIntelligence,
) -> tuple[int, str]:
    tender_codes = set(match.matched_mof_codes or [])

    if tender_codes & set(competitor_intel.low_competition_mof_codes):
        return (
            LOW_COMPETITION_SCORE,
            "Curated as a low-competition MOF code (config/competitor_intelligence.yaml).",
        )
    if tender_codes & set(competitor_intel.high_competition_mof_codes):
        return (
            HIGH_COMPETITION_SCORE,
            "Curated as a high-competition MOF code (config/competitor_intelligence.yaml).",
        )

    agency_upper = match.agency.upper()
    matching_competitors = [
        c
        for c in competitor_intel.known_competitors
        if tender_codes & set(str(code) for code in (c.get("mof_codes") or []))
        or any(agency_upper.find(str(a).upper()) != -1 for a in (c.get("agencies_observed") or []))
    ]
    if matching_competitors:
        names = ", ".join(c.get("name", "(unnamed)") for c in matching_competitors)
        return (
            KNOWN_COMPETITOR_SCORE,
            f"Known competitor(s) likely to bid: {names} (config/competitor_intelligence.yaml).",
        )

    if estimated_value_numeric is not None and estimated_value_numeric >= HEURISTIC_HIGH_VALUE_THRESHOLD:
        return (
            HEURISTIC_HIGH_COMPETITION_SCORE,
            "Heuristic estimate only (not real competitor data): larger tenders "
            f"(RM{HEURISTIC_HIGH_VALUE_THRESHOLD:,.0f}+) typically attract more competing bidders.",
        )
    if estimated_value_numeric is not None and estimated_value_numeric < HEURISTIC_LOW_VALUE_THRESHOLD:
        return (
            HEURISTIC_LOW_COMPETITION_SCORE,
            "Heuristic estimate only (not real competitor data): smaller-value tenders "
            f"(under RM{HEURISTIC_LOW_VALUE_THRESHOLD:,.0f}) typically attract fewer competing bidders.",
        )

    return NEUTRAL_SCORE, NOT_AVAILABLE_NOTE
