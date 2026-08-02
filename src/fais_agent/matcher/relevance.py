"""Tender relevance tiering for FAIS PROJECT SDN. BHD.'s event-services
business - a stricter classification layered on top of Phase 5's MOF-code
matching, built after a real false positive was found in production: the
generic keyword "tent" matched as a naive substring inside the Malay word
"KETENTERAMAN" (public order/security), pulling a completely unrelated
tender into the daily report.

Every tender falls into exactly one tier:

- Tier A - exact MOF code match. Authoritative (the government portal
  itself told us the tender's official category), so it is never rejected
  by a negative keyword - a negative hit is still recorded and shown in
  the reason for transparency, but doesn't change the tier.
- Tier B - no MOF code match, but a strong event-service signal
  (event_score >= STRONG_EVENT_THRESHOLD) with no negative keyword
  present. "Strong" deliberately requires hits in more than one DISTINCT
  TAXONOMY CATEGORY (config/event_taxonomy.yaml), not just more than one
  keyword - a title stuffed with near-synonyms of the same concept
  ("majlis", "majlis rasmi") must not score the same as a title that
  genuinely spans two different concepts (e.g. a roadshow AND branding).
- Tier C - some event-service signal, but below the Tier B bar. Recorded
  for transparency but does NOT automatically qualify for Manual Review
  (see qualifies_for_manual_review) - a human can still find it via
  data/processed/manual_review_dossiers.json's raw scoring if they want
  to look closer, but it doesn't get pushed into the daily digest.
- Tier D - ignored: either a negative keyword was detected, or there is no
  event-service signal at all.

Only Tier A and Tier B qualify for Manual Review / the Telegram digest -
see qualifies_for_manual_review and reporter/service.py's gating.

10-factor redesign note: negative_keywords and event_taxonomy are now
required parameters (loaded from config/negative_keywords.yaml and
config/event_taxonomy.yaml via matcher/config.py) instead of hardcoded
module constants - the business owner can tune both without touching
code, the same way tender_keywords.yaml already works. This module also
now provides assess_procurement_intent() (Factor 3 of the scoring
engine): a bare noun keyword hit ("Majlis" appearing anywhere) is weaker
evidence than a procurement-service VERB sitting near an event NOUN
("Perkhidmatan Mengurus Majlis Rasmi") - see
config/procurement_intent_patterns.yaml.
"""

import re
from dataclasses import asdict, dataclass

from .config import ProcurementIntentPatterns

TIER_A = "A"
TIER_B = "B"
TIER_C = "C"
TIER_D = "D"

TIER_LABELS = {
    TIER_A: "Tier A - Exact MOF code match",
    TIER_B: "Tier B - Strong event-service match",
    TIER_C: "Tier C - Weak event signal (below the auto-include threshold)",
    TIER_D: "Tier D - Ignored",
}

# event_score formula: the FIRST distinct taxonomy category hit alone only
# reaches EVENT_SCORE_BASE (deliberately below STRONG_EVENT_THRESHOLD) - a
# single generic word (e.g. a bare "souvenir" tender with no other event
# context) must not be enough to recommend a tender on its own. A second
# DISTINCT CATEGORY is what pushes a tender over the Tier B bar - counting
# categories rather than raw keyword hits stops synonym-stuffing within one
# concept from artificially inflating the score.
EVENT_SCORE_BASE = 40
EVENT_SCORE_PER_ADDITIONAL_HIT = 20
EVENT_SCORE_MAX = 95
EVENT_SCORE_MAX_COUNTED_HITS = 4
STRONG_EVENT_THRESHOLD = 60

# Factor 3 (Procurement Intent) scores.
PROCUREMENT_INTENT_PHRASE_SCORE = 90  # verb + noun within max_word_gap words
PROCUREMENT_INTENT_VERB_ONLY_SCORE = 45  # verb present, no nearby event noun
PROCUREMENT_INTENT_NO_SIGNAL_SCORE = 0


def _contains_keyword(haystack_lower: str, keyword: str) -> bool:
    """Word-boundary-aware match - a naive `keyword in haystack` substring
    check is exactly what let "tent" match inside "ketenteraman" in
    production. \\b works for both English and standard Malay text (word
    boundaries are transitions between \\w and non-\\w characters, which
    covers spaces/punctuation in both languages).
    """
    pattern = r"\b" + re.escape(keyword.lower()) + r"\b"
    return re.search(pattern, haystack_lower) is not None


def _find_keyword_hits(haystack_lower: str, keywords: list[str]) -> list[str]:
    return [kw for kw in keywords if _contains_keyword(haystack_lower, kw)]


def _categories_hit(
    haystack_lower: str, event_taxonomy: dict[str, list[str]]
) -> dict[str, list[str]]:
    """{category_name: [matched keywords]} for every taxonomy category with
    at least one word-boundary hit.
    """
    hits = {}
    for category, keywords in event_taxonomy.items():
        matched = _find_keyword_hits(haystack_lower, keywords)
        if matched:
            hits[category] = matched
    return hits


def _event_score(categories_hit: dict[str, list[str]]) -> int:
    if not categories_hit:
        return 0
    counted = min(len(categories_hit), EVENT_SCORE_MAX_COUNTED_HITS)
    return min(EVENT_SCORE_MAX, EVENT_SCORE_BASE + EVENT_SCORE_PER_ADDITIONAL_HIT * (counted - 1))


@dataclass(frozen=True)
class TenderRelevance:
    """The result of tiering one tender for FAIS's event-services scope."""

    tier: str
    event_score: int
    matched_positive_keywords: list[str]
    detected_negative_keywords: list[str]
    qualifies_for_manual_review: bool
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "TenderRelevance":
        return TenderRelevance(**data)


def assess_relevance(
    title: str,
    agency: str,
    has_exact_mof_match: bool,
    negative_keywords: list[str],
    event_taxonomy: dict[str, list[str]],
) -> TenderRelevance:
    haystack_lower = f"{title} {agency}".lower()
    negative_hits = _find_keyword_hits(haystack_lower, negative_keywords)
    categories_hit = _categories_hit(haystack_lower, event_taxonomy)
    positive_hits = sorted({kw for keywords in categories_hit.values() for kw in keywords})
    event_score = _event_score(categories_hit)

    if has_exact_mof_match:
        tier = TIER_A
        reason = "Exact MOF code match - authoritative, included regardless of keyword signals."
        if negative_hits:
            reason += (
                f" Note: negative keyword(s) detected ({', '.join(negative_hits)}) but "
                "overridden by the official MOF code match."
            )
        return TenderRelevance(
            tier=tier,
            event_score=event_score,
            matched_positive_keywords=positive_hits,
            detected_negative_keywords=negative_hits,
            qualifies_for_manual_review=True,
            reason=reason,
        )

    if negative_hits:
        return TenderRelevance(
            tier=TIER_D,
            event_score=event_score,
            matched_positive_keywords=positive_hits,
            detected_negative_keywords=negative_hits,
            qualifies_for_manual_review=False,
            reason=f"Excluded: negative keyword(s) detected - {', '.join(negative_hits)}.",
        )

    if event_score >= STRONG_EVENT_THRESHOLD:
        return TenderRelevance(
            tier=TIER_B,
            event_score=event_score,
            matched_positive_keywords=positive_hits,
            detected_negative_keywords=[],
            qualifies_for_manual_review=True,
            reason=(
                f"Strong event-service match ({event_score}/100) across "
                f"{len(categories_hit)} distinct concept(s) via keyword(s): "
                f"{', '.join(positive_hits)}."
            ),
        )

    if event_score > 0:
        return TenderRelevance(
            tier=TIER_C,
            event_score=event_score,
            matched_positive_keywords=positive_hits,
            detected_negative_keywords=[],
            qualifies_for_manual_review=False,
            reason=(
                f"Weak event signal ({event_score}/100) via keyword(s): {', '.join(positive_hits)} "
                f"- below the {STRONG_EVENT_THRESHOLD} threshold required for automatic inclusion."
            ),
        )

    return TenderRelevance(
        tier=TIER_D,
        event_score=0,
        matched_positive_keywords=[],
        detected_negative_keywords=[],
        qualifies_for_manual_review=False,
        reason="No event-related keywords detected and no MOF code match - ignored.",
    )


def assess_procurement_intent(
    title: str, agency: str, patterns: ProcurementIntentPatterns
) -> tuple[int, list[str]]:
    """Factor 3 - recognizes genuine procurement-SERVICE intent
    (a verb like "mengurus"/"manage" sitting near an event noun like
    "majlis"/"ceremony") rather than a bare noun appearing anywhere in the
    text. Returns (score, evidence keywords).
    """
    haystack_lower = f"{title} {agency}".lower()
    tokens = re.findall(r"\w+", haystack_lower)

    verb_set = {v.lower() for v in patterns.verbs}
    noun_set = {n.lower() for n in patterns.nouns}

    verb_positions = [i for i, tok in enumerate(tokens) if tok in verb_set]
    noun_positions = [i for i, tok in enumerate(tokens) if tok in noun_set]

    if verb_positions and noun_positions:
        min_gap = min(abs(v - n) for v in verb_positions for n in noun_positions)
        if min_gap <= patterns.max_word_gap:
            evidence = sorted(
                {tokens[i] for i in verb_positions} | {tokens[i] for i in noun_positions}
            )
            return PROCUREMENT_INTENT_PHRASE_SCORE, evidence

    if verb_positions:
        evidence = sorted({tokens[i] for i in verb_positions})
        return PROCUREMENT_INTENT_VERB_ONLY_SCORE, evidence

    return PROCUREMENT_INTENT_NO_SIGNAL_SCORE, []
