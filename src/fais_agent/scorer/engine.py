"""Opportunity scoring for FAIS PROJECT SDN. BHD.'s government-event-
management business - not "does this tender exist" (Phase 5's job) but
"is this a tender we have a realistic chance of winning and profiting
from". Seven factors feed a 0-100 score, each normalized to 0-100 and
weighted:

- exact_mof_match (30%)      - Phase 5's own match score (exact code = 100,
                                keyword guess = 40-85, no match = 0). MOF
                                codes are the highest-priority signal.
- capability_match (25%)     - does the title/agency mention any of our
                                registered capabilities (config/capabilities.yaml)?
- scope_understanding (20%)  - genuine event-service PROCUREMENT INTENT, not
                                a bare keyword hit - reuses
                                matcher.relevance.assess_relevance()'s
                                event_score, which deliberately requires 2+
                                distinct positive keyword hits before calling
                                a tender a strong match (a single generic
                                word like "majlis" alone isn't enough - see
                                that module's docstring for why).
- agency_history (10%)       - NO automated historical win/loss tracking
                                exists yet (would need the not-yet-built
                                Award Result Agent). Falls back to the
                                manually curated config/agency_preferences.yaml
                                (empty by default) - neutral (50) otherwise,
                                never fabricated.
- tender_size (5%)           - estimated value if the title/agency states
                                one ("RM ..." pattern) - bigger potential
                                profit scores higher. Neutral (50) when no
                                value is stated, which is most of the time.
- competition_level (5%)     - NO competitor intelligence data exists yet
                                (would need the not-yet-built Competitor
                                Intelligence Agent) - always neutral (50),
                                honestly noted in competitors_note rather
                                than a fabricated number.
- submission_urgency (5%)    - too little time to bid well scores low, a
                                comfortable window scores highest, very far
                                off scores moderately (priorities may change).
"""

import re
from datetime import date, datetime

from ..matcher.models import MATCH_TYPE_EXACT_MOF_CODE, TenderMatch
from ..matcher.relevance import STRONG_EVENT_THRESHOLD, assess_relevance
from ..profile.models import Capability
from .config import AgencyPreferences
from .models import RISK_HIGH, RISK_LOW, RISK_MEDIUM, OpportunityScore

WEIGHTS = {
    "exact_mof_match": 0.30,
    "capability_match": 0.25,
    "scope_understanding": 0.20,
    "agency_history": 0.10,
    "tender_size": 0.05,
    "competition_level": 0.05,
    "submission_urgency": 0.05,
}

# Checked as a substring, not an exact match - real "Kategori Perolehan"
# values are often compound, e.g. "Perkhidmatan Bukan Perunding" (Non-
# Consulting Services) or "Perkhidmatan Perunding" (Consulting Services),
# not just the plain root word.
CATEGORY_FIT_SCORES = {
    "perkhidmatan": 100,  # Services (incl. variants) - our core business
    "bekalan": 50,  # Supply - partial fit (we do rent/supply items)
    "kerja": 20,  # Works/construction - poor fit
}
DEFAULT_CATEGORY_FIT_SCORE = 50  # unknown category (e.g. ePerolehan doesn't expose one)

CAPABILITY_MATCH_SCORE_PER_HIT = 40

NEGATIVE_KEYWORD_SCOPE_PENALTY = 30

AGENCY_HISTORY_NEUTRAL_SCORE = 50
COMPETITION_LEVEL_NEUTRAL_SCORE = 50
COMPETITORS_NOTE = (
    "Not available - no competitor intelligence data has been collected yet "
    "(depends on the not-yet-built Competitor Intelligence Agent)."
)

VALUE_PATTERN = re.compile(r"RM\s?([\d][\d,]*(?:\.\d{1,2})?)", re.IGNORECASE)
TENDER_SIZE_NEUTRAL_SCORE = 50

# "Always use MOF codes as highest priority": an exact MOF code match is
# the government portal ITSELF confirming this tender's official category
# matches ours - that must never be diluted below Highly Recommended by a
# weaker secondary factor (most commonly capability_match, since
# config/capabilities.yaml's names are English and most real tender titles
# are Malay - a real, known limitation, not a bug to silently accept).
EXACT_MOF_MATCH_SCORE_FLOOR = 70

# Must Bid / Highly Recommended / Worth Reviewing / Low Priority / Ignore
STAR_THRESHOLDS = [(85, 5), (70, 4), (50, 3), (30, 2)]
TIER_LABELS = {
    5: "Must Bid",
    4: "Highly Recommended",
    3: "Worth Reviewing",
    2: "Low Priority",
    1: "Ignore",
}


def _parse_closing_date(raw: str | None) -> date | None:
    if not raw:
        return None
    date_part = raw.strip().split(" ")[0]
    try:
        return datetime.strptime(date_part, "%d/%m/%Y").date()
    except ValueError:
        return None


def _submission_urgency_score(days_remaining: int | None) -> int:
    if days_remaining is None:
        return 50
    if days_remaining < 0:
        return 0
    if days_remaining < 3:
        return 30
    if days_remaining <= 7:
        return 60
    if days_remaining <= 21:
        return 100
    if days_remaining <= 45:
        return 80
    return 60


def _capability_match_score(haystack: str, capabilities: list[Capability]) -> int:
    hits = [c.name for c in capabilities if c.name.lower() in haystack]
    return min(100, CAPABILITY_MATCH_SCORE_PER_HIT * len(hits))


def _category_fit_score(category: str | None) -> int:
    normalized = (category or "").strip().lower()
    for keyword, score in CATEGORY_FIT_SCORES.items():
        if keyword in normalized:
            return score
    return DEFAULT_CATEGORY_FIT_SCORE


def _agency_history_score(agency: str, preferences: AgencyPreferences) -> int:
    agency_upper = agency.upper()
    if any(pref in agency_upper for pref in preferences.preferred_agencies):
        return 100
    if any(avoid in agency_upper for avoid in preferences.avoid_agencies):
        return 0
    return AGENCY_HISTORY_NEUTRAL_SCORE


def _extract_estimated_value(haystack: str) -> tuple[str | None, float | None]:
    match = VALUE_PATTERN.search(haystack)
    if not match:
        return None, None
    try:
        numeric = float(match.group(1).replace(",", ""))
    except ValueError:
        return match.group(0), None
    return match.group(0), numeric


def _tender_size_score(numeric_value: float | None) -> int:
    if numeric_value is None:
        return TENDER_SIZE_NEUTRAL_SCORE
    if numeric_value >= 500_000:
        return 90
    if numeric_value >= 100_000:
        return 75
    if numeric_value >= 20_000:
        return 60
    return 40


def _star_count(score: int) -> int:
    for threshold, stars in STAR_THRESHOLDS:
        if score >= threshold:
            return stars
    return 1


def _star_rating_string(star_count: int) -> str:
    return "★" * star_count + "☆" * (5 - star_count)


def _risk_level(match: TenderMatch, days_remaining: int | None) -> str:
    if days_remaining is not None and days_remaining < 3:
        return RISK_HIGH
    if match.match_type == MATCH_TYPE_EXACT_MOF_CODE and (
        days_remaining is None or days_remaining >= 7
    ):
        return RISK_LOW
    return RISK_MEDIUM


def _recommended_action(star_count: int, risk_level: str, days_remaining: int | None) -> str:
    if days_remaining is not None and days_remaining < 0:
        return "This tender's closing date has already passed - do not pursue."

    action_by_stars = {
        5: "Must Bid - strong win probability. Prepare and submit a bid as a priority.",
        4: "Highly Recommended - strong fit. Prepare a competitive bid.",
        3: "Worth Reviewing - assess scope, resourcing, and profit margin before committing.",
        2: "Low Priority - only pursue if capacity allows and nothing better-fitting is pending.",
        1: "Ignore - low win probability or poor fit for our event-management scope.",
    }
    action = action_by_stars[star_count]

    if days_remaining is not None and 0 <= days_remaining < 3:
        action += (
            f" Urgent: only {days_remaining} day(s) left to close - "
            f"act immediately if pursuing."
        )
    elif risk_level == RISK_HIGH:
        action += " Flagged high risk - review carefully before committing resources."

    return action


def _build_positive_reasons(
    match: TenderMatch,
    factor_scores: dict[str, int],
    relevance_event_score: int,
    relevance_keywords: list[str],
    days_remaining: int | None,
) -> list[str]:
    reasons = []
    if match.match_type == MATCH_TYPE_EXACT_MOF_CODE:
        reasons.append(
            f"Exact MOF code match ({match.matched_mof_code}) - officially confirmed scope "
            "fit, our highest-confidence signal."
        )
    if factor_scores["capability_match"] >= 80:
        reasons.append("Strong overlap with our registered event-management capabilities.")
    elif factor_scores["capability_match"] >= 40:
        reasons.append("Partial overlap with our registered capabilities.")
    # Checked directly against the event-score threshold (not the tier
    # field) so this shows for ANY tender with strong keyword signal, not
    # just Tier B - an exact MOF match (Tier A) can have equally strong
    # keyword evidence, and that's still worth surfacing.
    if relevance_event_score >= STRONG_EVENT_THRESHOLD and relevance_keywords:
        reasons.append(
            f"Strong event-service procurement intent via: {', '.join(relevance_keywords)}."
        )
    if _category_fit_score(match.category) >= 100:
        reasons.append("Tender category is 'Perkhidmatan' (Services) - fits our core business model.")
    if days_remaining is not None and 7 <= days_remaining <= 45:
        reasons.append(
            f"Comfortable submission window ({days_remaining} day(s)) to prepare a "
            "competitive proposal."
        )
    if not reasons:
        reasons.append("Meets our minimum MOF/capability relevance bar.")
    return reasons


def _build_negative_risks(
    match: TenderMatch,
    factor_scores: dict[str, int],
    detected_negative_keywords: list[str],
    days_remaining: int | None,
) -> list[str]:
    risks = []
    if detected_negative_keywords:
        risks.append(
            f"Title/agency also mentions non-core-scope term(s): "
            f"{', '.join(detected_negative_keywords)} - verify the tender's actual scope "
            "carefully before bidding."
        )
    if match.match_type != MATCH_TYPE_EXACT_MOF_CODE:
        risks.append(
            "MOF code inferred from keywords, not officially confirmed by the source - "
            "verify the real Kod Bidang before committing resources."
        )
    if factor_scores["capability_match"] < 40:
        risks.append(
            "Limited capability keyword overlap - part of the scope may be outside our "
            "core expertise."
        )
    if days_remaining is not None and days_remaining < 7:
        risks.append(
            f"Urgent closing date - only {days_remaining} day(s) remaining to prepare a "
            "competitive bid."
        )
    elif days_remaining is None:
        risks.append(
            "Closing date not stated in the listing - confirm the real deadline before "
            "committing resources."
        )
    risks.append(
        "No historical agency win-rate or competitor intelligence data available yet - "
        "assess this opportunity qualitatively."
    )
    return risks


def _build_score_reason(
    factor_scores: dict[str, int],
    opportunity_score: int,
    days_remaining: int | None,
) -> str:
    days_text = f"{days_remaining} day(s) remaining" if days_remaining is not None else "unknown"
    parts = [
        f"exact MOF match {factor_scores['exact_mof_match']}/100 (30% weight)",
        f"capability match {factor_scores['capability_match']}/100 (25%)",
        f"scope understanding {factor_scores['scope_understanding']}/100 (20%)",
        f"agency history {factor_scores['agency_history']}/100 (10%)",
        f"tender size {factor_scores['tender_size']}/100 (5%)",
        f"competition level {factor_scores['competition_level']}/100 (5%, no data - neutral)",
        f"submission urgency {factor_scores['submission_urgency']}/100 (5%, {days_text})",
    ]
    return f"Overall opportunity score {opportunity_score}/100 - " + "; ".join(parts) + "."


def score_opportunity(
    match: TenderMatch,
    capabilities: list[Capability],
    keyword_map: dict[str, list[str]],
    agency_preferences: AgencyPreferences,
    today: date | None = None,
) -> OpportunityScore:
    today = today or date.today()

    closing = _parse_closing_date(match.closing_date)
    days_remaining = (closing - today).days if closing else None

    full_haystack = f"{match.title} {match.agency}".lower()

    relevance = assess_relevance(
        match.title, match.agency, has_exact_mof_match=match.match_type == MATCH_TYPE_EXACT_MOF_CODE
    )
    scope_score = relevance.event_score
    if relevance.detected_negative_keywords:
        scope_score = max(0, scope_score - NEGATIVE_KEYWORD_SCOPE_PENALTY)

    estimated_value_text, estimated_value_numeric = _extract_estimated_value(full_haystack)

    factor_scores = {
        "exact_mof_match": match.score,
        "capability_match": _capability_match_score(full_haystack, capabilities),
        "scope_understanding": scope_score,
        "agency_history": _agency_history_score(match.agency, agency_preferences),
        "tender_size": _tender_size_score(estimated_value_numeric),
        "competition_level": COMPETITION_LEVEL_NEUTRAL_SCORE,
        "submission_urgency": _submission_urgency_score(days_remaining),
    }

    raw_score = sum(WEIGHTS[name] * value for name, value in factor_scores.items())
    opportunity_score = max(0, min(100, round(raw_score)))
    if match.match_type == MATCH_TYPE_EXACT_MOF_CODE:
        opportunity_score = max(opportunity_score, EXACT_MOF_MATCH_SCORE_FLOOR)

    star_count = _star_count(opportunity_score)
    risk_level = _risk_level(match, days_remaining)

    return OpportunityScore(
        source_id=match.source_id,
        tender_ref=match.tender_ref,
        title=match.title,
        agency=match.agency,
        match_type=match.match_type,
        matched_mof_code=match.matched_mof_code,
        matched_mof_codes=match.matched_mof_codes,
        matched_mof_description=match.matched_mof_description,
        match_reason=match.reason,
        category=match.category,
        closing_date=match.closing_date,
        days_remaining=days_remaining,
        detail_url=match.detail_url,
        factor_scores=factor_scores,
        opportunity_score=opportunity_score,
        star_rating=_star_rating_string(star_count),
        tier_label=TIER_LABELS[star_count],
        risk_level=risk_level,
        recommended_action=_recommended_action(star_count, risk_level, days_remaining),
        score_reason=_build_score_reason(factor_scores, opportunity_score, days_remaining),
        estimated_value=estimated_value_text,
        positive_reasons=_build_positive_reasons(
            match, factor_scores, relevance.event_score, relevance.matched_positive_keywords, days_remaining
        ),
        negative_risks=_build_negative_risks(
            match, factor_scores, relevance.detected_negative_keywords, days_remaining
        ),
        competitors_note=COMPETITORS_NOTE,
    )


def score_opportunities(
    matches: list[TenderMatch],
    capabilities: list[Capability],
    keyword_map: dict[str, list[str]],
    agency_preferences: AgencyPreferences,
    today: date | None = None,
) -> list[OpportunityScore]:
    return [
        score_opportunity(match, capabilities, keyword_map, agency_preferences, today)
        for match in matches
    ]
