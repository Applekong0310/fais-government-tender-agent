"""Opportunity scoring engine: star ratings, risk levels, recommended actions."""

from .config import AgencyPreferences, load_agency_preferences
from .engine import score_opportunities, score_opportunity
from .models import RISK_HIGH, RISK_LOW, RISK_MEDIUM, OpportunityScore
from .service import score_all_current_opportunities, score_matches
from .storage import load_scores, save_scores

__all__ = [
    "AgencyPreferences",
    "load_agency_preferences",
    "score_opportunity",
    "score_opportunities",
    "OpportunityScore",
    "RISK_LOW",
    "RISK_MEDIUM",
    "RISK_HIGH",
    "score_matches",
    "score_all_current_opportunities",
    "load_scores",
    "save_scores",
]
