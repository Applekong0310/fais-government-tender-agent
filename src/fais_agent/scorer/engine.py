"""Opportunity scoring for FAIS PROJECT SDN. BHD.'s government-event-
management business - not "does this tender exist" (Phase 5's job) but
"do we have a realistic chance of WINNING this, and profiting from it".
The goal is never "find every tender," it's "identify only tenders FAIS
has a real chance of winning" - the way a professional government-tender
consulting engagement would evaluate an opportunity, not a keyword search
engine.

Ten factors feed the 0-100 opportunity_score, each normalized to 0-100 and
weighted:

- exact_mof_match (20%)         - Phase 5's own match score (exact code =
                                    100, keyword guess = 40-85, no match =
                                    0). The single highest-priority signal:
                                    the government portal itself confirming
                                    this tender's official category matches
                                    ours.
- capability_match (12%)        - genuine overlap with our registered
                                    capabilities (config/capabilities.yaml),
                                    matched via config/capability_concept_map.yaml's
                                    real English+Malay keyword sets per
                                    capability - not a naive check of
                                    whether the capability's bare English
                                    NAME appears verbatim in a Malay title
                                    (which barely ever fired).
- procurement_intent (10%)      - genuine PROCUREMENT-SERVICE intent:
                                    a verb like "mengurus"/"manage" sitting
                                    near an event noun like "majlis"/
                                    "ceremony" (matcher.relevance.
                                    assess_procurement_intent) is much
                                    stronger evidence than a bare noun
                                    appearing anywhere in the text.
- event_industry_match (12%)    - broad event-industry taxonomy match
                                    (matcher.relevance.assess_relevance's
                                    event_score, config/event_taxonomy.yaml)
                                    - recognizes event-service intent even
                                    when the literal keyword isn't in a
                                    flat list, by concept rather than by
                                    single word.
- agency_behaviour (10%)        - agency purchasing-behaviour intelligence
                                    built from the persistent historical
                                    archive (intelligence/history_store.py)
                                    - honestly neutral ("insufficient
                                    historical data yet") until enough
                                    observations accumulate; a manual
                                    config/agency_preferences.yaml call
                                    always wins first, unchanged from
                                    before.
- historical_pattern (8%)       - similar past tenders from the SAME
                                    agency for the SAME MOF code(s), also
                                    from the historical archive - same
                                    honesty rule: neutral until there's
                                    real data to compare against.
- estimated_competition (8%)    - config/competitor_intelligence.yaml
                                    (curated MOF-code/competitor entries)
                                    with an honestly-labeled heuristic
                                    fallback (bigger tenders draw more
                                    bidders) - never a fabricated
                                    competitor name or win rate.
- estimated_profitability (8%)  - blends extracted tender value (now also
                                    catches "RM x - RM y" ranges, taking
                                    the upper bound), category fit
                                    (services/supply/works), and submission
                                    complexity - degrades honestly to
                                    "value not stated, qualitative only"
                                    when no RM amount is found (most
                                    tenders).
- submission_complexity (6%)    - reuses manual_review.engine.build_requirements_checklist()'s
                                    real CIDB/ISO/bank-guarantee/technical-
                                    proposal/presentation detection as a
                                    live scoring input (not just a
                                    Manual-Review-only side effect);
                                    degrades to a category/value proxy
                                    before a real document exists. Also
                                    where submission-deadline urgency lives
                                    in this 10-factor model (a tight
                                    closing window makes a submission
                                    harder to complete well, which is
                                    exactly what this factor measures) -
                                    risk_level/recommended_action below
                                    still separately reference
                                    days_remaining directly for their own,
                                    unweighted urgency labeling.
- proposal_readiness (6%)       - reuses manual_review.engine.assess_readiness()'s
                                    real knowledge/ documents cross-check
                                    as a live scoring input (not just a
                                    separate Telegram section).

exact_mof_match + capability_match + procurement_intent + event_industry_match
+ agency_behaviour + historical_pattern + estimated_competition +
estimated_profitability + submission_complexity + proposal_readiness =
20+12+10+12+10+8+8+8+6+6 = 100%.

**Exact MOF code matches are floored at 70** (EXACT_MOF_MATCH_SCORE_FLOOR)
even if every other factor is weak - an authoritative government-confirmed
MOF match must never be scored as low priority just because the tender
title is in Malay and doesn't literally contain an English capability
keyword.
"""

import re
from dataclasses import replace
from datetime import date, datetime

from ..matcher.models import MATCH_TYPE_EXACT_MOF_CODE, TenderMatch
from ..matcher.relevance import (
    PROCUREMENT_INTENT_PHRASE_SCORE,
    STRONG_EVENT_THRESHOLD,
    _find_keyword_hits,
    assess_procurement_intent,
    assess_relevance,
)
from ..intelligence.agency_profile import (
    agency_behaviour_score,
    build_agency_profile,
    find_similar_historical_tenders,
    historical_pattern_score,
)
from ..intelligence.competitor_intelligence import estimate_competition
from ..profile.models import Capability
from .config import ScoringContext
from .models import RISK_HIGH, RISK_LOW, RISK_MEDIUM, OpportunityScore

WEIGHTS = {
    "exact_mof_match": 0.20,
    "capability_match": 0.12,
    "procurement_intent": 0.10,
    "event_industry_match": 0.12,
    "agency_behaviour": 0.10,
    "historical_pattern": 0.08,
    "estimated_competition": 0.08,
    "estimated_profitability": 0.08,
    "submission_complexity": 0.06,
    "proposal_readiness": 0.06,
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

# Applied to event_industry_match when a negative keyword is ALSO present
# alongside a genuine event signal (an ambiguous title, not a hard Tier D
# exclusion - matcher/engine.py already zeroes a pure negative-keyword
# keyword-fallback match before it gets here).
NEGATIVE_KEYWORD_SCOPE_PENALTY = 30

VALUE_PATTERN = re.compile(r"RM\s?([\d][\d,]*(?:\.\d{1,2})?)", re.IGNORECASE)
# Catches "RM50,000 - RM80,000" / "RM50,000 hingga RM80,000" style ranges -
# takes the UPPER bound, since a BD director sizing an opportunity cares
# about the ceiling.
VALUE_RANGE_PATTERN = re.compile(
    r"RM\s?([\d][\d,]*(?:\.\d{1,2})?)\s*(?:-|hingga|to)\s*RM\s?([\d][\d,]*(?:\.\d{1,2})?)",
    re.IGNORECASE,
)
TENDER_SIZE_NEUTRAL_SCORE = 50

REQUIREMENT_FLAG_FIELDS = (
    "needs_cidb",
    "needs_iso",
    "needs_presentation",
    "needs_company_profile",
    "needs_bank_guarantee",
    "needs_past_experience",
    "needs_technical_proposal",
)
COMPLEXITY_EASE_FLOOR = 10
COMPLEXITY_EASE_PER_REQUIREMENT = 15
COMPLEXITY_PROXY_SIMPLE_SCORE = 70
COMPLEXITY_PROXY_COMPLEX_SCORE = 40
COMPLEXITY_PROXY_NEUTRAL_SCORE = 50
COMPLEXITY_HIGH_VALUE_THRESHOLD = 500_000
COMPLEXITY_LOW_VALUE_THRESHOLD = 100_000
COMPLEXITY_URGENCY_CAP_OVERDUE = 0
COMPLEXITY_URGENCY_CAP_CRITICAL = 20  # < 3 days remaining
COMPLEXITY_URGENCY_CAP_TIGHT = 50  # <= 7 days remaining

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
    5: "MUST BID",
    4: "HIGH PRIORITY",
    3: "REVIEW",
    2: "LOW PRIORITY",
    1: "IGNORE",
}


def _parse_closing_date(raw: str | None) -> date | None:
    if not raw:
        return None
    date_part = raw.strip().split(" ")[0]
    try:
        return datetime.strptime(date_part, "%d/%m/%Y").date()
    except ValueError:
        return None


def _capability_match_score(
    haystack_lower: str, capabilities: list[Capability], capability_concept_map: dict[str, dict]
) -> tuple[int, list[str]]:
    hit_names = []
    for capability in capabilities:
        entry = capability_concept_map.get(capability.id)
        if not entry:
            continue
        keywords = entry.get("keywords") or []
        if _find_keyword_hits(haystack_lower, keywords):
            hit_names.append(capability.name)

    score = min(100, CAPABILITY_MATCH_SCORE_PER_HIT * len(hit_names))
    return score, hit_names


def _category_fit_score(category: str | None) -> int:
    normalized = (category or "").strip().lower()
    for keyword, score in CATEGORY_FIT_SCORES.items():
        if keyword in normalized:
            return score
    return DEFAULT_CATEGORY_FIT_SCORE


def _extract_estimated_value(haystack: str) -> tuple[str | None, float | None]:
    range_match = VALUE_RANGE_PATTERN.search(haystack)
    if range_match:
        try:
            numeric = float(range_match.group(2).replace(",", ""))
        except ValueError:
            numeric = None
        return range_match.group(0), numeric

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


def _submission_complexity_score(
    checklist, category: str | None, estimated_value_numeric: float | None, days_remaining: int | None
) -> tuple[int, str]:
    """Higher = SIMPLER/EASIER to submit (consistent with every other
    factor's "higher is better" convention feeding the weighted sum).
    """
    detected = [field for field in REQUIREMENT_FLAG_FIELDS if getattr(checklist, field)]
    if detected:
        ease = max(COMPLEXITY_EASE_FLOOR, 100 - COMPLEXITY_EASE_PER_REQUIREMENT * len(detected))
        labels = ", ".join(field.replace("needs_", "").replace("_", " ") for field in detected)
        note = (
            f"{len(detected)} requirement(s) detected in the tender text ({labels}) - each "
            "detected requirement reduces the ease-of-submission score."
        )
    else:
        category_fit = _category_fit_score(category)
        if category_fit >= 100 and (
            estimated_value_numeric is None or estimated_value_numeric < COMPLEXITY_LOW_VALUE_THRESHOLD
        ):
            ease = COMPLEXITY_PROXY_SIMPLE_SCORE
        elif category_fit <= 20 or (
            estimated_value_numeric is not None and estimated_value_numeric >= COMPLEXITY_HIGH_VALUE_THRESHOLD
        ):
            ease = COMPLEXITY_PROXY_COMPLEX_SCORE
        else:
            ease = COMPLEXITY_PROXY_NEUTRAL_SCORE
        note = (
            "No explicit requirement keywords detected in the tender text yet (titles rarely "
            "state them) - estimated from category/value only; confirm from the real document "
            "once available."
        )

    if days_remaining is not None and days_remaining < 0:
        ease = COMPLEXITY_URGENCY_CAP_OVERDUE
        note += " Closing date has already passed."
    elif days_remaining is not None and days_remaining < 3:
        ease = min(ease, COMPLEXITY_URGENCY_CAP_CRITICAL)
        note += f" Only {days_remaining} day(s) left to close - very little time to prepare."
    elif days_remaining is not None and days_remaining <= 7:
        ease = min(ease, COMPLEXITY_URGENCY_CAP_TIGHT)
        note += f" Only {days_remaining} day(s) left to close - tight preparation window."

    return ease, note


def _estimated_profitability_score(
    estimated_value_numeric: float | None, category_fit_score: int, complexity_ease_score: int
) -> tuple[int, str]:
    if estimated_value_numeric is not None:
        size_score = _tender_size_score(estimated_value_numeric)
        score = round(0.5 * size_score + 0.3 * category_fit_score + 0.2 * complexity_ease_score)
        note = (
            f"Estimated tender value ~RM{estimated_value_numeric:,.0f} factored with category "
            "fit and submission complexity."
        )
    else:
        score = round(0.5 * category_fit_score + 0.5 * complexity_ease_score)
        note = (
            "Tender value not stated in the title/agency text - profitability estimated "
            "qualitatively from category fit and submission complexity only."
        )
    return max(0, min(100, score)), note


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
        5: "MUST BID - strong win probability. Prepare and submit a bid as a priority.",
        4: "HIGH PRIORITY - strong fit. Prepare a competitive bid.",
        3: "REVIEW - assess scope, resourcing, and profit margin before committing.",
        2: "LOW PRIORITY - only pursue if capacity allows and nothing better-fitting is pending.",
        1: "IGNORE - low win probability or poor fit for our event-management scope.",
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
    relevance,
    procurement_evidence: list[str],
    capability_hits: list[str],
    days_remaining: int | None,
    readiness,
) -> list[str]:
    reasons = []
    if match.match_type == MATCH_TYPE_EXACT_MOF_CODE:
        reasons.append(
            f"Exact MOF code match ({match.matched_mof_code}) - officially confirmed scope "
            "fit, our highest-confidence signal."
        )
    if factor_scores["capability_match"] >= 80:
        reasons.append(
            f"Strong overlap with our registered capabilities: {', '.join(capability_hits)}."
        )
    elif factor_scores["capability_match"] >= 40:
        reasons.append(f"Partial overlap with our registered capabilities: {', '.join(capability_hits)}.")
    if factor_scores["procurement_intent"] >= PROCUREMENT_INTENT_PHRASE_SCORE:
        reasons.append(
            f"Clear procurement-service intent detected in the wording ({', '.join(procurement_evidence)})."
        )
    if relevance.event_score >= STRONG_EVENT_THRESHOLD and relevance.matched_positive_keywords:
        reasons.append(
            f"Strong event-service procurement intent via: {', '.join(relevance.matched_positive_keywords)}."
        )
    if _category_fit_score(match.category) >= 100:
        reasons.append("Tender category is 'Perkhidmatan' (Services) - fits our core business model.")
    if days_remaining is not None and 7 <= days_remaining <= 45:
        reasons.append(
            f"Comfortable submission window ({days_remaining} day(s)) to prepare a "
            "competitive proposal."
        )
    if factor_scores["proposal_readiness"] >= 80:
        reasons.append(
            f"Strong proposal readiness - {readiness.readiness_percentage}% of what this "
            "tender needs is already on file."
        )
    if not reasons:
        reasons.append("Meets our minimum MOF/capability relevance bar.")
    return reasons


def _build_negative_risks(
    match: TenderMatch,
    factor_scores: dict[str, int],
    relevance,
    days_remaining: int | None,
    readiness,
    agency_note: str,
    historical_note: str,
) -> list[str]:
    risks = []
    if relevance.detected_negative_keywords:
        risks.append(
            f"Title/agency also mentions non-core-scope term(s): "
            f"{', '.join(relevance.detected_negative_keywords)} - verify the tender's actual scope "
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
    if readiness.gaps:
        risks.append(f"Proposal readiness gap(s): {'; '.join(readiness.gaps)}.")
    if "insufficient historical data" in agency_note.lower() and "insufficient historical data" in historical_note.lower():
        risks.append(
            "Limited historical data on this agency's purchasing behaviour and past tender "
            "patterns yet - assess this opportunity qualitatively; confidence will improve as "
            "the historical archive accumulates more observations."
        )
    if factor_scores["estimated_competition"] < 40:
        risks.append("Estimated competition appears higher than average for this type of tender.")
    return risks


def _build_score_reason(
    factor_scores: dict[str, int],
    opportunity_score: int,
) -> str:
    parts = [
        f"exact MOF match {factor_scores['exact_mof_match']}/100 (20% weight)",
        f"capability match {factor_scores['capability_match']}/100 (12%)",
        f"procurement intent {factor_scores['procurement_intent']}/100 (10%)",
        f"event industry match {factor_scores['event_industry_match']}/100 (12%)",
        f"agency behaviour {factor_scores['agency_behaviour']}/100 (10%)",
        f"historical pattern {factor_scores['historical_pattern']}/100 (8%)",
        f"estimated competition {factor_scores['estimated_competition']}/100 (8%)",
        f"estimated profitability {factor_scores['estimated_profitability']}/100 (8%)",
        f"submission complexity {factor_scores['submission_complexity']}/100 (6%)",
        f"proposal readiness {factor_scores['proposal_readiness']}/100 (6%)",
    ]
    return f"Overall opportunity score {opportunity_score}/100 - " + "; ".join(parts) + "."


def score_opportunity(
    match: TenderMatch,
    context: ScoringContext,
    today: date | None = None,
) -> OpportunityScore:
    # Lazy import: manual_review depends on scorer (it calls
    # score_opportunity to compute a dossier's Winning Probability), and
    # scorer/models.py depends on manual_review.models (RequirementsChecklist/
    # TenderReadiness types) - a top-level "from ..manual_review.engine
    # import ..." here would create a real circular import. Deferring to
    # call time breaks the cycle: by the time this function actually runs,
    # both packages have already finished loading.
    from ..manual_review.engine import assess_readiness, build_requirements_checklist

    today = today or date.today()

    closing = _parse_closing_date(match.closing_date)
    days_remaining = (closing - today).days if closing else None

    full_haystack = f"{match.title} {match.agency}".lower()

    relevance = assess_relevance(
        match.title,
        match.agency,
        has_exact_mof_match=match.match_type == MATCH_TYPE_EXACT_MOF_CODE,
        negative_keywords=context.negative_keywords,
        event_taxonomy=context.event_taxonomy,
    )
    event_industry_score = relevance.event_score
    if relevance.detected_negative_keywords:
        event_industry_score = max(0, event_industry_score - NEGATIVE_KEYWORD_SCOPE_PENALTY)

    capability_score, capability_hits = _capability_match_score(
        full_haystack, context.capabilities, context.capability_concept_map
    )
    procurement_intent_score, procurement_evidence = assess_procurement_intent(
        match.title, match.agency, context.procurement_intent_patterns
    )

    agency_profile = build_agency_profile(match.agency, context.history)
    agency_behaviour_value, agency_note = agency_behaviour_score(
        match.agency, context.agency_preferences, agency_profile
    )

    similar_tenders = find_similar_historical_tenders(match, context.history)
    historical_pattern_value, historical_note = historical_pattern_score(similar_tenders)

    estimated_value_text, estimated_value_numeric = _extract_estimated_value(full_haystack)

    estimated_competition_value, competition_note = estimate_competition(
        match, estimated_value_numeric, context.competitor_intel
    )

    # winning_probability is a throwaway placeholder here - only the
    # needs_*/budget fields are used internally; the checklist is rebuilt
    # below with the tender's real final opportunity_score before it's
    # ever surfaced to a caller.
    checklist = build_requirements_checklist(full_haystack, 0)
    category_fit = _category_fit_score(match.category)
    complexity_score, complexity_note = _submission_complexity_score(
        checklist, match.category, estimated_value_numeric, days_remaining
    )

    profitability_score, profitability_note = _estimated_profitability_score(
        estimated_value_numeric, category_fit, complexity_score
    )

    readiness = assess_readiness(checklist, context.knowledge_base)

    factor_scores = {
        "exact_mof_match": match.score,
        "capability_match": capability_score,
        "procurement_intent": procurement_intent_score,
        "event_industry_match": event_industry_score,
        "agency_behaviour": agency_behaviour_value,
        "historical_pattern": historical_pattern_value,
        "estimated_competition": estimated_competition_value,
        "estimated_profitability": profitability_score,
        "submission_complexity": complexity_score,
        "proposal_readiness": readiness.readiness_percentage,
    }

    raw_score = sum(WEIGHTS[name] * value for name, value in factor_scores.items())
    opportunity_score = max(0, min(100, round(raw_score)))
    if match.match_type == MATCH_TYPE_EXACT_MOF_CODE:
        opportunity_score = max(opportunity_score, EXACT_MOF_MATCH_SCORE_FLOOR)

    checklist = replace(checklist, winning_probability=opportunity_score)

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
        advertised_date=match.advertised_date,
        days_remaining=days_remaining,
        detail_url=match.detail_url,
        factor_scores=factor_scores,
        opportunity_score=opportunity_score,
        star_rating=_star_rating_string(star_count),
        tier_label=TIER_LABELS[star_count],
        risk_level=risk_level,
        recommended_action=_recommended_action(star_count, risk_level, days_remaining),
        score_reason=_build_score_reason(factor_scores, opportunity_score),
        estimated_value=estimated_value_text,
        estimated_value_numeric=estimated_value_numeric,
        positive_reasons=_build_positive_reasons(
            match, factor_scores, relevance, procurement_evidence, capability_hits, days_remaining, readiness
        ),
        negative_risks=_build_negative_risks(
            match, factor_scores, relevance, days_remaining, readiness, agency_note, historical_note
        ),
        competitors_note=competition_note,
        agency_intelligence_note=agency_note,
        historical_pattern_note=historical_note,
        profitability_note=profitability_note,
        checklist=checklist,
        readiness=readiness,
    )


def score_opportunities(
    matches: list[TenderMatch],
    context: ScoringContext,
    today: date | None = None,
) -> list[OpportunityScore]:
    return [score_opportunity(match, context, today) for match in matches]
