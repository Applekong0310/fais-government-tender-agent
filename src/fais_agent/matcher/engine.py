"""Core matching logic: compares one tender listing against our MOF codes.

Matching rules (in priority order):
1. If the tender itself reports a MOF code (e.g. MyProcurement's "Kod Bidang"),
   compare it EXACTLY against our registered MOF codes. This is authoritative -
   no keyword fallback is used when a code is present, matching or not.
2. If the tender has no MOF code (e.g. ePerolehan's list view), fall back to
   searching its title/agency text for keywords tied to our MOF codes
   (config/tender_keywords.yaml, itself derived from our capabilities) -
   UNLESS a negative keyword (config/negative_keywords.yaml, passed in as
   negative_keywords) is present, in which case the tender is rejected
   outright regardless of any positive keyword hit. This exists because a
   real production false positive showed a generic keyword ("tent")
   matching as a naive substring inside an unrelated Malay word
   ("ketenteraman") - the negative-keyword check uses word-boundary
   matching (relevance._contains_keyword) specifically to avoid repeating
   that mistake here.
3. If neither produces a match, the tender scores 0.
"""

from ..monitor.models import TenderListing
from ..profile.models import MofCode
from .models import (
    EXACT_MATCH_SCORE,
    KEYWORD_MATCH_BASE_SCORE,
    KEYWORD_MATCH_MAX_COUNTED_HITS,
    KEYWORD_MATCH_MAX_SCORE,
    KEYWORD_MATCH_SCORE_PER_HIT,
    MATCH_TYPE_EXACT_MOF_CODE,
    MATCH_TYPE_KEYWORD,
    MATCH_TYPE_NO_MATCH,
    TenderMatch,
)
from .relevance import _find_keyword_hits


def _base_fields(listing: TenderListing) -> dict:
    return {
        "source_id": listing.source_id,
        "tender_ref": listing.tender_ref,
        "title": listing.title,
        "agency": listing.agency,
        "tender_mof_code": listing.mof_code,
        "closing_date": listing.closing_date,
        "detail_url": listing.detail_url,
        "category": listing.category,
        "advertised_date": listing.advertised_date,
    }


def _split_mof_codes(raw: str) -> list[str]:
    """A tender can require multiple registered fields at once - e.g.
    MyProcurement's "Kod Bidang" is sometimes a comma-separated list like
    "010302, 010601, 221401". Split defensively even for the common
    single-code case.
    """
    return [code.strip() for code in raw.split(",") if code.strip()]


def _match_by_exact_mof_code(
    listing: TenderListing, our_codes_by_code: dict[str, MofCode]
) -> TenderMatch:
    tender_codes = _split_mof_codes(listing.mof_code)
    matched_codes = [
        our_codes_by_code[code] for code in tender_codes if code in our_codes_by_code
    ]

    if matched_codes:
        primary = matched_codes[0]
        descriptions = ", ".join(f"{m.code} ({m.description})" for m in matched_codes)
        return TenderMatch(
            **_base_fields(listing),
            match_type=MATCH_TYPE_EXACT_MOF_CODE,
            score=EXACT_MATCH_SCORE,
            matched_mof_code=primary.code,
            matched_mof_description=primary.description,
            matched_mof_codes=[m.code for m in matched_codes],
            matched_keywords=[],
            reason=f"Exact MOF code match: {descriptions}.",
        )

    return TenderMatch(
        **_base_fields(listing),
        match_type=MATCH_TYPE_NO_MATCH,
        score=0,
        matched_mof_code=None,
        matched_mof_description=None,
        matched_keywords=[],
        reason=(
            f"Tender's MOF code(s) '{listing.mof_code}' do not include any of our "
            f"registered MOF codes."
        ),
    )


def _match_by_keywords(
    listing: TenderListing,
    our_codes_by_code: dict[str, MofCode],
    keyword_map: dict[str, list[str]],
    negative_keywords: list[str],
) -> TenderMatch:
    haystack = f"{listing.title} {listing.agency}".lower()

    negative_hits = _find_keyword_hits(haystack, negative_keywords)
    if negative_hits:
        return TenderMatch(
            **_base_fields(listing),
            match_type=MATCH_TYPE_NO_MATCH,
            score=0,
            matched_mof_code=None,
            matched_mof_description=None,
            matched_keywords=[],
            reason=(
                f"Excluded: negative keyword(s) detected in title/agency - "
                f"{', '.join(negative_hits)}. Not relevant to our event-services scope."
            ),
        )

    best_code = None
    best_hits: list[str] = []
    for code, keywords in keyword_map.items():
        hits = _find_keyword_hits(haystack, keywords)
        if len(hits) > len(best_hits):
            best_code, best_hits = code, hits

    if best_code is None or not best_hits:
        return TenderMatch(
            **_base_fields(listing),
            match_type=MATCH_TYPE_NO_MATCH,
            score=0,
            matched_mof_code=None,
            matched_mof_description=None,
            matched_keywords=[],
            reason=(
                "No MOF code provided by the source, and no capability "
                "keywords were found in the tender title/agency."
            ),
        )

    matched = our_codes_by_code.get(best_code)
    description = matched.description if matched else "(description unavailable)"

    counted_hits = min(len(best_hits), KEYWORD_MATCH_MAX_COUNTED_HITS)
    score = min(
        KEYWORD_MATCH_MAX_SCORE,
        KEYWORD_MATCH_BASE_SCORE + KEYWORD_MATCH_SCORE_PER_HIT * counted_hits,
    )

    return TenderMatch(
        **_base_fields(listing),
        match_type=MATCH_TYPE_KEYWORD,
        score=score,
        matched_mof_code=best_code,
        matched_mof_description=description,
        matched_mof_codes=[best_code],
        matched_keywords=best_hits,
        reason=(
            f"No MOF code provided by the source; matched MOF code {best_code} "
            f"({description}) via keyword(s): {', '.join(best_hits)}."
        ),
    )


def match_tender(
    listing: TenderListing,
    our_mof_codes: list[MofCode],
    keyword_map: dict[str, list[str]],
    negative_keywords: list[str],
) -> TenderMatch:
    our_codes_by_code = {code.code: code for code in our_mof_codes}

    if listing.mof_code:
        return _match_by_exact_mof_code(listing, our_codes_by_code)

    return _match_by_keywords(listing, our_codes_by_code, keyword_map, negative_keywords)


def match_tenders(
    listings: list[TenderListing],
    our_mof_codes: list[MofCode],
    keyword_map: dict[str, list[str]],
    negative_keywords: list[str],
) -> list[TenderMatch]:
    return [
        match_tender(listing, our_mof_codes, keyword_map, negative_keywords) for listing in listings
    ]
