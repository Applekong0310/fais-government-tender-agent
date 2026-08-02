"""Agency intelligence built from the historical archive
(intelligence/history_store.py) - Factor 5 (Agency Purchasing Behaviour)
and Factor 6 (Similar Historical Tender Pattern) of the opportunity
scoring engine.

Both factors are honest about data scarcity by design: with too few
observations to say anything real, they return a neutral score (50) and
say so explicitly, exactly like today's agency_history/competition_level
factors already do for an empty config/agency_preferences.yaml - never a
fabricated number dressed up as intelligence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .history_store import HistoricalTenderRecord

if TYPE_CHECKING:
    from ..matcher.models import TenderMatch
    from ..scorer.config import AgencyPreferences

# Below this many recorded observations for an agency, agency_behaviour_score
# stays neutral rather than claiming a confident read on its behaviour.
MIN_OBSERVATIONS_FOR_CONFIDENCE = 3

# Below this many similar historical tenders, historical_pattern_score stays
# neutral rather than claiming a confident pattern match.
MIN_SIMILAR_FOR_CONFIDENCE = 2

# Reserved for an explicit manual "preferred agency" call in
# config/agency_preferences.yaml - accumulated history alone never reaches it.
MAX_INFERRED_SCORE = 90


@dataclass(frozen=True)
class AgencyProfile:
    """What the historical archive currently shows about one agency."""

    agency: str
    observation_count: int
    matched_mof_codes: dict[str, int]
    avg_opportunity_score: float | None
    avg_estimated_value: float | None
    first_seen_date: str | None
    last_seen_date: str | None


def build_agency_profile(
    agency: str, history: list[HistoricalTenderRecord]
) -> AgencyProfile:
    agency_upper = agency.strip().upper()
    records = [r for r in history if r.agency.strip().upper() == agency_upper]

    if not records:
        return AgencyProfile(
            agency=agency,
            observation_count=0,
            matched_mof_codes={},
            avg_opportunity_score=None,
            avg_estimated_value=None,
            first_seen_date=None,
            last_seen_date=None,
        )

    mof_histogram: dict[str, int] = {}
    for record in records:
        for code in record.matched_mof_codes:
            mof_histogram[code] = mof_histogram.get(code, 0) + 1

    values = [r.estimated_value_numeric for r in records if r.estimated_value_numeric is not None]
    dates = sorted(r.recorded_date for r in records)

    return AgencyProfile(
        agency=agency,
        observation_count=len(records),
        matched_mof_codes=mof_histogram,
        avg_opportunity_score=sum(r.opportunity_score for r in records) / len(records),
        avg_estimated_value=(sum(values) / len(values)) if values else None,
        first_seen_date=dates[0],
        last_seen_date=dates[-1],
    )


def agency_behaviour_score(
    agency: str, agency_preferences: "AgencyPreferences", profile: AgencyProfile
) -> tuple[int, str]:
    """A manual config/agency_preferences.yaml call always wins first
    (unchanged from today's behaviour); otherwise scales with accumulated
    history, capped below the manual-override ceiling.
    """
    agency_upper = agency.upper()
    if any(pref in agency_upper for pref in agency_preferences.preferred_agencies):
        return 100, "Manually marked as a preferred agency (config/agency_preferences.yaml)."
    if any(avoid in agency_upper for avoid in agency_preferences.avoid_agencies):
        return 0, "Manually marked as an agency to avoid (config/agency_preferences.yaml)."

    if profile.observation_count < MIN_OBSERVATIONS_FOR_CONFIDENCE:
        return (
            50,
            f"Insufficient historical data yet ({profile.observation_count} observation(s) "
            "on file for this agency) - neutral until more accumulates.",
        )

    frequency_component = min(100, 40 + 10 * profile.observation_count)
    quality_component = profile.avg_opportunity_score if profile.avg_opportunity_score is not None else 50
    score = min(MAX_INFERRED_SCORE, round(0.5 * frequency_component + 0.5 * quality_component))
    note = (
        f"Based on {profile.observation_count} historical observation(s) for this agency "
        f"(avg opportunity score {round(profile.avg_opportunity_score or 0)}/100, "
        f"first seen {profile.first_seen_date}, most recent {profile.last_seen_date})."
    )
    return score, note


def find_similar_historical_tenders(
    match: "TenderMatch", history: list[HistoricalTenderRecord], limit: int = 5
) -> list[HistoricalTenderRecord]:
    """Same agency AND at least one overlapping matched MOF code, excluding
    the tender itself if it's already on file.
    """
    agency_upper = match.agency.strip().upper()
    match_codes = set(match.matched_mof_codes or [])

    similar = [
        record
        for record in history
        if record.agency.strip().upper() == agency_upper
        and record.tender_ref != match.tender_ref
        and set(record.matched_mof_codes) & match_codes
    ]
    similar.sort(key=lambda r: r.recorded_date, reverse=True)
    return similar[:limit]


def historical_pattern_score(similar: list[HistoricalTenderRecord]) -> tuple[int, str]:
    if len(similar) < MIN_SIMILAR_FOR_CONFIDENCE:
        return (
            50,
            f"Insufficient historical data yet ({len(similar)} similar tender(s) found for "
            "this agency/MOF-code pair) - neutral until more accumulates.",
        )

    avg_score = sum(r.opportunity_score for r in similar) / len(similar)
    score = min(MAX_INFERRED_SCORE, round(avg_score))
    note = (
        f"Found {len(similar)} similar historical tender(s) from this agency for the same "
        f"MOF code(s), averaging {round(avg_score)}/100 opportunity score."
    )
    return score, note
