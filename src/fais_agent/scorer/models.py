"""Data structures for opportunity scoring results."""

from dataclasses import asdict, dataclass

from ..manual_review.models import RequirementsChecklist, TenderReadiness

RISK_LOW = "low"
RISK_MEDIUM = "medium"
RISK_HIGH = "high"


@dataclass(frozen=True)
class OpportunityScore:
    """The full opportunity assessment for one already-matched tender,
    from FAIS PROJECT SDN. BHD.'s government-event-management business
    perspective - see scorer/engine.py's module docstring for the
    10-factor formula this is built from.
    """

    source_id: str
    tender_ref: str
    title: str
    agency: str
    match_type: str
    matched_mof_code: str | None
    matched_mof_codes: list[str]
    matched_mof_description: str | None
    match_reason: str
    category: str | None
    closing_date: str | None
    days_remaining: int | None
    detail_url: str | None
    factor_scores: dict[str, int]
    opportunity_score: int
    star_rating: str
    tier_label: str
    risk_level: str
    recommended_action: str
    score_reason: str
    estimated_value: str | None
    estimated_value_numeric: float | None
    positive_reasons: list[str]
    negative_risks: list[str]
    competitors_note: str
    agency_intelligence_note: str
    historical_pattern_note: str
    profitability_note: str
    checklist: RequirementsChecklist
    readiness: TenderReadiness
    advertised_date: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "OpportunityScore":
        checklist = data.get("checklist")
        if isinstance(checklist, dict):
            checklist = RequirementsChecklist(**checklist)
        readiness = data.get("readiness")
        if isinstance(readiness, dict):
            readiness = TenderReadiness(**readiness)
        return OpportunityScore(**{**data, "checklist": checklist, "readiness": readiness})
