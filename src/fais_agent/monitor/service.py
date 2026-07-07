"""Orchestrates fetching + parsing + new-listing detection for tender sources."""

from dataclasses import dataclass
from pathlib import Path

from . import state as state_module
from .fetcher import fetch_html, fetch_myprocurement_fragments
from .models import TenderListing
from .parsers import PARSERS
from .parsers.myprocurement import parse_myprocurement
from .sources import TenderSource, load_tender_sources


def find_new_listings(
    listings: list[TenderListing], seen_refs: set[str]
) -> list[TenderListing]:
    """Pure function: which listings have a tender_ref not already in seen_refs."""
    return [listing for listing in listings if listing.tender_ref not in seen_refs]


def fetch_listings_for_source(source: TenderSource) -> list[TenderListing]:
    """Fetches and parses all currently listed tenders for one source."""
    if source.parser == "myprocurement_ajax":
        if not source.api_url:
            raise ValueError(f"Source '{source.id}' uses myprocurement_ajax but has no api_url")
        fragments = fetch_myprocurement_fragments(
            source.url,
            source.api_url,
            max_pages=source.max_pages,
            items_per_page=source.items_per_page,
        )
        listings = []
        for fragment in fragments:
            listings.extend(parse_myprocurement(fragment, source_id=source.id))
        return listings

    parser = PARSERS.get(source.parser)
    if parser is None:
        raise ValueError(f"Unknown parser type: {source.parser!r}")

    html = fetch_html(source.url)
    return parser(html, source_id=source.id)


@dataclass(frozen=True)
class MonitorResult:
    source_id: str
    source_name: str
    total_fetched: int
    new_listings: list[TenderListing]


def check_source_for_new_listings(
    source: TenderSource, state_dir: Path = state_module.DEFAULT_STATE_DIR
) -> MonitorResult:
    listings = fetch_listings_for_source(source)
    seen_refs = state_module.load_seen_refs(source.id, state_dir)

    new_listings = find_new_listings(listings, seen_refs)

    all_refs = seen_refs | {listing.tender_ref for listing in listings}
    state_module.save_seen_refs(source.id, all_refs, state_dir)

    return MonitorResult(
        source_id=source.id,
        source_name=source.name,
        total_fetched=len(listings),
        new_listings=new_listings,
    )


def check_all_sources(
    config_dir: Path | None = None,
    state_dir: Path = state_module.DEFAULT_STATE_DIR,
) -> list[MonitorResult]:
    sources = load_tender_sources(config_dir) if config_dir else load_tender_sources()
    results = []
    for source in sources:
        if not source.enabled:
            continue
        results.append(check_source_for_new_listings(source, state_dir))
    return results
