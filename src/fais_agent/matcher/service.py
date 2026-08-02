"""Orchestrates fetching current tenders from all sources and matching them."""

from pathlib import Path

from ..monitor.models import TenderListing
from ..monitor.service import fetch_listings_for_source
from ..monitor.sources import load_tender_sources
from ..profile import load_mof_codes, load_tender_keywords
from . import storage
from .config import load_negative_keywords
from .engine import match_tenders
from .models import TenderMatch

# A match must score at least this high to be worth saving as an "opportunity".
DEFAULT_MIN_SCORE_TO_SAVE = 1


def fetch_all_current_listings(config_dir: Path | None = None) -> list[TenderListing]:
    """Fetches every currently listed tender from every enabled source
    (not just newly discovered ones - matching applies to everything live).
    """
    sources = load_tender_sources(config_dir) if config_dir else load_tender_sources()

    listings = []
    for source in sources:
        if not source.enabled:
            continue
        listings.extend(fetch_listings_for_source(source))
    return listings


def match_all_current_tenders(
    min_score_to_save: int = DEFAULT_MIN_SCORE_TO_SAVE,
    output_path: Path = storage.DEFAULT_OUTPUT_PATH,
) -> list[TenderMatch]:
    """Fetches, matches, and saves results. Returns EVERY match evaluated
    (including score-0 ones); only matches scoring >= min_score_to_save are
    written to disk.
    """
    our_mof_codes = load_mof_codes()
    keyword_map = load_tender_keywords()
    negative_keywords = load_negative_keywords()

    listings = fetch_all_current_listings()
    matches = match_tenders(listings, our_mof_codes, keyword_map, negative_keywords)

    to_save = [match for match in matches if match.score >= min_score_to_save]
    storage.save_matches(to_save, output_path)

    return matches
