"""Business Recommendation (Step 8 of the 10-factor redesign): a decisive
YES/NO/MAYBE bid verdict for the day's best opportunity - built once here
and reused by both the Markdown executive report (reporter/engine.py) and
the Telegram digest (notifier/formatter.py) so the two surfaces can never
disagree with each other. Consolidates what used to be two separate,
near-duplicate implementations of the same "Would I bid?" logic.

Pure decision-data logic only, no formatting - each caller renders these
seven fields in whatever shape its own medium needs (Markdown section vs.
Telegram plain text).

MAYBE exists because a bare YES/NO was too blunt for two real cases: a
strong Manual Review lead whose real document hasn't been reviewed yet
(more honest than a flat NO - there IS a live opportunity, just an
unconfirmed one), and a well-scoring tender that's nonetheless flagged
high risk (e.g. closing in under 3 days) - a 90-scored tender closing
tomorrow deserves a considered MAYBE, not a blind YES.
"""

from dataclasses import dataclass

from ..manual_review.models import ManualReviewDossier
from ..scorer.models import RISK_HIGH, OpportunityScore

DECISION_YES = "YES"
DECISION_NO = "NO"
DECISION_MAYBE = "MAYBE"

YES_MIN_SCORE = 70
MAYBE_MIN_SCORE = 50


@dataclass(frozen=True)
class BusinessVerdict:
    """The Head of Government Business Development's decisive call for the
    day, covering every angle a real bid/no-bid decision needs.
    """

    decision: str  # YES / NO / MAYBE
    why: str
    commercial_opportunity: str
    commercial_risk: str
    operational_risk: str
    preparation_effort: str
    estimated_roi: str


def _no_relevant_opportunities_verdict() -> BusinessVerdict:
    return BusinessVerdict(
        decision=DECISION_NO,
        why="No relevant opportunities were found today.",
        commercial_opportunity="None today.",
        commercial_risk="N/A.",
        operational_risk="N/A.",
        preparation_effort="N/A.",
        estimated_roi="N/A.",
    )


def _manual_review_lead_verdict(dossier: ManualReviewDossier) -> BusinessVerdict:
    probability = dossier.checklist.winning_probability
    readiness = dossier.readiness
    return BusinessVerdict(
        decision=DECISION_MAYBE,
        why=(
            f"{dossier.title} ({dossier.agency}) is our best Manual Review lead at "
            f"{probability}% estimated match, but its real document hasn't been reviewed "
            "yet - download and confirm scope before committing."
        ),
        commercial_opportunity="Cannot be assessed until the real tender document is reviewed.",
        commercial_risk="Unknown competitor landscape - no document has been reviewed yet.",
        operational_risk="Unknown until the real document is reviewed.",
        preparation_effort=(
            f"{'Ready' if readiness.overall_ready else 'Gap(s) present'} on what's detectable so "
            f"far ({readiness.readiness_percentage}%) - confirm against the real document."
        ),
        estimated_roi="Not assessable until the real document is reviewed.",
    )


def build_business_verdict(
    scores: list[OpportunityScore], manual_review_dossiers: list[ManualReviewDossier]
) -> BusinessVerdict:
    top = scores[0] if scores else None

    if top is None:
        if manual_review_dossiers:
            best_manual = max(manual_review_dossiers, key=lambda d: d.checklist.winning_probability)
            return _manual_review_lead_verdict(best_manual)
        return _no_relevant_opportunities_verdict()

    if top.opportunity_score >= YES_MIN_SCORE and top.risk_level != RISK_HIGH:
        decision = DECISION_YES
    elif top.opportunity_score >= MAYBE_MIN_SCORE:
        decision = DECISION_MAYBE
    else:
        decision = DECISION_NO

    why = f"{top.title} ({top.agency}) scores {top.opportunity_score}% ({top.tier_label})."
    if top.positive_reasons:
        why += " " + " ".join(top.positive_reasons)

    commercial_opportunity = (
        f"Tender value {top.estimated_value} stated. {top.profitability_note}"
        if top.estimated_value
        else top.profitability_note
    )

    commercial_risk = top.competitors_note
    if top.agency_intelligence_note:
        commercial_risk += " " + top.agency_intelligence_note

    operational_risk = f"{top.risk_level.capitalize()} risk."
    if top.negative_risks:
        operational_risk += " " + " ".join(top.negative_risks)

    readiness = top.readiness
    preparation_effort = (
        f"{'Ready' if readiness.overall_ready else 'Gap(s) present'} - "
        f"{readiness.readiness_percentage}% of what this tender needs is already on file."
    )
    if readiness.gaps:
        preparation_effort += " " + " ".join(readiness.gaps)
    if readiness.reminders:
        preparation_effort += " " + " ".join(readiness.reminders)

    estimated_roi = (
        f"Estimated profitability {top.factor_scores.get('estimated_profitability', 'N/A')}/100. "
        f"{top.profitability_note}"
    )

    return BusinessVerdict(
        decision=decision,
        why=why,
        commercial_opportunity=commercial_opportunity,
        commercial_risk=commercial_risk,
        operational_risk=operational_risk,
        preparation_effort=preparation_effort,
        estimated_roi=estimated_roi,
    )
