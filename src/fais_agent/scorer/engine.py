"""Opportunity scoring: layers a richer 0-100 score, star rating, risk level,
and recommended action on top of Phase 5's MOF-code matching results.

Seven factors feed the score, each normalized to 0-100 and weighted:

- mof_match (35%)          - Phase 5's own match score (exact code = 100,
                              keyword guess = 40-85, no match = 0).
- capability_match (15%)   - does the title/agency mention any of our named
                              capabilities (config/capabilities.yaml)?
- title_relevance (10%)    - how many of our MOF-code keywords appear in the
                              tender TITLE specifically.
- category_fit (10%)       - "Perkhidmatan" (Services) fits our business best
                              since we are a services company; "Bekalan"
                              (Supply) is a partial fit; "Kerja" (Works) is a
                              poor fit; unknown (e.g. ePerolehan) is neutral.
- keyword_breadth (10%)    - how many DIFFERENT MOF-code keyword categories
                              are touched anywhere in the title/agency (a
                              tender relevant to several of our capabilities
                              at once is a stronger fit than one relevant to
                              just one).
- agency_signal (10%)      - optional config/agency_preferences.yaml; neutral
                              (50) until you record known-good/known-bad
                              agencies.
- closing_date_urgency(10%)- too little time to bid well scores low, a
                              comfortable window scores highest, very far off
                              scores moderately (priorities may change).
"""

from datetime import date, datetime

from ..matcher.models import MATCH_TYPE_EXACT_MOF_CODE, TenderMatch
from ..profile.models import Capability
from .config import AgencyPreferences
from .models import RISK_HIGH, RISK_LOW, RISK_MEDIUM, OpportunityScore

WEIGHTS = {
    "mof_match": 0.35,
    "capability_match": 0.15,
    "title_relevance": 0.10,
    "category_fit": 0.10,
    "keyword_breadth": 0.10,
    "agency_signal": 0.10,
    "closing_date_urgency": 0.10,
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
TITLE_RELEVANCE_SCORE_PER_HIT = 30
KEYWORD_BREADTH_SCORE_PER_CATEGORY = 35

STAR_THRESHOLDS = [(85, 5), (65, 4), (45, 3), (25, 2)]


def _parse_closing_date(raw: str | None) -> date | None:
    if not raw:
        return None
    date_part = raw.strip().split(" ")[0]
    try:
        return datetime.strptime(date_part, "%d/%m/%Y").date()
    except ValueError:
        return None


def _closing_date_urgency_score(days_remaining: int | None) -> int:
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


def _title_relevance_score(title_haystack: str, keyword_map: dict[str, list[str]]) -> int:
    all_keywords = {kw.lower() for keywords in keyword_map.values() for kw in keywords}
    hits = [kw for kw in all_keywords if kw in title_haystack]
    return min(100, TITLE_RELEVANCE_SCORE_PER_HIT * len(hits))


def _keyword_breadth_score(haystack: str, keyword_map: dict[str, list[str]]) -> int:
    categories_touched = sum(
        1
        for keywords in keyword_map.values()
        if any(kw.lower() in haystack for kw in keywords)
    )
    return min(100, KEYWORD_BREADTH_SCORE_PER_CATEGORY * categories_touched)


def _category_fit_score(category: str | None) -> int:
    normalized = (category or "").strip().lower()
    for keyword, score in CATEGORY_FIT_SCORES.items():
        if keyword in normalized:
            return score
    return DEFAULT_CATEGORY_FIT_SCORE


def _agency_signal_score(agency: str, preferences: AgencyPreferences) -> int:
    agency_upper = agency.upper()
    if any(pref in agency_upper for pref in preferences.preferred_agencies):
        return 100
    if any(avoid in agency_upper for avoid in preferences.avoid_agencies):
        return 0
    return 50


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
        5: "Strongly recommended - prepare and submit a bid as soon as possible.",
        4: "Recommended - review the tender details and prepare a bid.",
        3: "Worth reviewing - assess fit and resource availability before committing.",
        2: "Low priority - only pursue if capacity allows and nothing higher-priority is pending.",
        1: "Not recommended - low relevance to our registered capabilities.",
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


def _build_score_reason(
    factor_scores: dict[str, int],
    opportunity_score: int,
    category: str | None,
    days_remaining: int | None,
) -> str:
    days_text = f"{days_remaining} day(s) remaining" if days_remaining is not None else "unknown"
    parts = [
        f"MOF match {factor_scores['mof_match']}/100 (35% weight)",
        f"capability match {factor_scores['capability_match']}/100 (15%)",
        f"title relevance {factor_scores['title_relevance']}/100 (10%)",
        f"category fit {factor_scores['category_fit']}/100 (10%, category={category or 'unknown'})",
        f"keyword breadth {factor_scores['keyword_breadth']}/100 (10%)",
        f"agency signal {factor_scores['agency_signal']}/100 (10%)",
        f"closing-date urgency {factor_scores['closing_date_urgency']}/100 (10%, {days_text})",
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

    title_haystack = match.title.lower()
    full_haystack = f"{match.title} {match.agency}".lower()

    factor_scores = {
        "mof_match": match.score,
        "capability_match": _capability_match_score(full_haystack, capabilities),
        "title_relevance": _title_relevance_score(title_haystack, keyword_map),
        "category_fit": _category_fit_score(match.category),
        "keyword_breadth": _keyword_breadth_score(full_haystack, keyword_map),
        "agency_signal": _agency_signal_score(match.agency, agency_preferences),
        "closing_date_urgency": _closing_date_urgency_score(days_remaining),
    }

    raw_score = sum(WEIGHTS[name] * value for name, value in factor_scores.items())
    opportunity_score = max(0, min(100, round(raw_score)))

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
        risk_level=risk_level,
        recommended_action=_recommended_action(star_count, risk_level, days_remaining),
        score_reason=_build_score_reason(
            factor_scores, opportunity_score, match.category, days_remaining
        ),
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
