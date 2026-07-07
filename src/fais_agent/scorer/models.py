"""Data structures for opportunity scoring results."""

from dataclasses import asdict, dataclass

RISK_LOW = "low"
RISK_MEDIUM = "medium"
RISK_HIGH = "high"


@dataclass(frozen=True)
class OpportunityScore:
    """The full opportunity assessment for one already-matched tender."""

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
    risk_level: str
    recommended_action: str
    score_reason: str

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "OpportunityScore":
        return OpportunityScore(**data)
