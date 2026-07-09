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
- Tier B - no MOF code match, but a strong event-service keyword signal
  (event_score >= STRONG_EVENT_THRESHOLD) with no negative keyword
  present. "Strong" deliberately requires more than one keyword hit (see
  EVENT_SCORE_PER_HIT) - a single generic word should never be enough to
  recommend a tender on its own.
- Tier C - some event-service signal, but below the Tier B bar. Recorded
  for transparency but does NOT automatically qualify for Manual Review
  (see qualifies_for_manual_review) - a human can still find it via
  data/processed/manual_review_dossiers.json's raw scoring if they want
  to look closer, but it doesn't get pushed into the daily digest.
- Tier D - ignored: either a negative keyword was detected, or there is no
  event-service signal at all.

Only Tier A and Tier B qualify for Manual Review / the Telegram digest -
see qualifies_for_manual_review and reporter/service.py's gating.
"""

import re
from dataclasses import asdict, dataclass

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

# Keywords that indicate a tender is NOT event-services work, even if it
# happens to also contain an event-related word - these take priority over
# any positive signal (except an authoritative Tier A exact MOF match).
NEGATIVE_KEYWORDS = [
    "pakaian",
    "uniform",
    "jahit",
    "keselamatan",
    "pembersihan",
    "mencuci",
    "rumput",
    "sampah",
    "longkang",
    "makanan mentah",
    "bekalan makanan",
    "penyelenggaraan bangunan",
    "repair",
    "maintenance",
    "construction",
    "medical supply",
    "security service",
]

# Keywords that indicate genuine event-services relevance (English + Malay
# variants of the same concepts, since tender titles use both).
POSITIVE_EVENT_KEYWORDS = [
    "event management",
    "pengurusan acara",
    "majlis",
    "penganjuran",
    "exhibition",
    "pameran",
    "booth",
    "reruai",
    "roadshow",
    "carnival",
    "karnival",
    "conference",
    "persidangan",
    "seminar",
    "audio visual",
    "sistem bunyi",
    "pa system",
    "led screen",
    "stage",
    "pentas",
    "backdrop",
    "photography",
    "fotografi",
    "videography",
    "rakaman video",
    "souvenir",
    "cenderamata",
    "decoration",
    "hiasan",
    "tourism promotion",
    "promosi pelancongan",
    "launching",
    "pelancaran",
]

# event_score formula: the FIRST keyword hit alone only reaches
# EVENT_SCORE_BASE (deliberately below STRONG_EVENT_THRESHOLD) - a single
# generic word (e.g. a bare "souvenir" tender with no other event context)
# must not be enough to recommend a tender by itself. A second hit is what
# pushes a tender over the Tier B bar.
EVENT_SCORE_BASE = 40
EVENT_SCORE_PER_ADDITIONAL_HIT = 20
EVENT_SCORE_MAX = 95
EVENT_SCORE_MAX_COUNTED_HITS = 4
STRONG_EVENT_THRESHOLD = 60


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


def _event_score(positive_hits: list[str]) -> int:
    if not positive_hits:
        return 0
    counted = min(len(positive_hits), EVENT_SCORE_MAX_COUNTED_HITS)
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


def assess_relevance(title: str, agency: str, has_exact_mof_match: bool) -> TenderRelevance:
    haystack_lower = f"{title} {agency}".lower()
    negative_hits = _find_keyword_hits(haystack_lower, NEGATIVE_KEYWORDS)
    positive_hits = _find_keyword_hits(haystack_lower, POSITIVE_EVENT_KEYWORDS)
    event_score = _event_score(positive_hits)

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
                f"Strong event-service match ({event_score}/100) via keyword(s): "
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
