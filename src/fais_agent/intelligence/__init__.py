"""Persistent business intelligence that accumulates across daily runs:
tender history, agency purchasing behaviour, and competitor intelligence.

Unlike data/matched_tenders.json / data/scored_opportunities.json (fully
regenerated every run by design - see matcher/scorer storage modules),
data/history/tender_history.jsonl is append-only and is the one place this
project remembers anything from one day to the next. Everything in this
package is deliberately honest about data scarcity: a factor with too few
observations to say anything real returns a neutral score and says so,
rather than fabricating a number - see history_store.py, agency_profile.py,
competitor_intelligence.py.
"""

from .agency_profile import (
    AgencyProfile,
    agency_behaviour_score,
    build_agency_profile,
    find_similar_historical_tenders,
    historical_pattern_score,
)
from .competitor_intelligence import (
    CompetitorIntelligence,
    estimate_competition,
    load_competitor_intelligence,
)
from .history_store import HistoricalTenderRecord, append_new_records, load_history

__all__ = [
    "HistoricalTenderRecord",
    "append_new_records",
    "load_history",
    "AgencyProfile",
    "build_agency_profile",
    "agency_behaviour_score",
    "find_similar_historical_tenders",
    "historical_pattern_score",
    "CompetitorIntelligence",
    "load_competitor_intelligence",
    "estimate_competition",
]
