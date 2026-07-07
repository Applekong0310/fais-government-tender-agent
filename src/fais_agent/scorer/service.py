"""Orchestrates fetching current matches and scoring them as opportunities."""

from pathlib import Path

from ..matcher.models import TenderMatch
from ..matcher.service import match_all_current_tenders
from ..profile import load_capabilities, load_tender_keywords
from . import storage
from .config import load_agency_preferences
from .engine import score_opportunities
from .models import OpportunityScore

# A tender must have at least some MOF relevance (score > 0 from Phase 5)
# to be worth running through the fuller opportunity scoring at all.
DEFAULT_MIN_MATCH_SCORE = 1


def score_matches(
    matches: list[TenderMatch], min_match_score: int = DEFAULT_MIN_MATCH_SCORE
) -> list[OpportunityScore]:
    capabilities = load_capabilities()
    keyword_map = load_tender_keywords()
    agency_preferences = load_agency_preferences()

    relevant = [match for match in matches if match.score >= min_match_score]
    return score_opportunities(relevant, capabilities, keyword_map, agency_preferences)


def score_all_current_opportunities(
    min_match_score: int = DEFAULT_MIN_MATCH_SCORE,
    output_path: Path = storage.DEFAULT_OUTPUT_PATH,
) -> list[OpportunityScore]:
    """Fetches tenders, matches them against our MOF codes (Phase 5), scores
    the matches as opportunities, and saves the result sorted best-first.
    """
    matches = match_all_current_tenders()
    scores = score_matches(matches, min_match_score)
    scores.sort(key=lambda score: score.opportunity_score, reverse=True)

    storage.save_scores(scores, output_path)
    return scores
