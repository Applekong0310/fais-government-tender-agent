"""Data structures for tender-to-MOF-code matching results."""

from dataclasses import asdict, dataclass, field

# Allowed values for TenderMatch.match_type
MATCH_TYPE_EXACT_MOF_CODE = "exact_mof_code"
MATCH_TYPE_KEYWORD = "keyword"
MATCH_TYPE_NO_MATCH = "no_match"

# Score reserved for an exact MOF code match - the highest possible confidence,
# since the government portal itself told us the tender's official category.
EXACT_MATCH_SCORE = 100

# Keyword matches are capped below EXACT_MATCH_SCORE - they are a fallback
# guess, never as reliable as an official MOF code match.
KEYWORD_MATCH_BASE_SCORE = 40
KEYWORD_MATCH_SCORE_PER_HIT = 15
KEYWORD_MATCH_MAX_SCORE = 85
KEYWORD_MATCH_MAX_COUNTED_HITS = 3


@dataclass(frozen=True)
class TenderMatch:
    """The result of comparing one tender listing against our MOF codes."""

    source_id: str
    tender_ref: str
    title: str
    agency: str
    tender_mof_code: str | None
    match_type: str
    score: int
    matched_mof_code: str | None
    matched_mof_description: str | None
    matched_keywords: list[str]
    reason: str
    closing_date: str | None = None
    detail_url: str | None = None
    category: str | None = None
    matched_mof_codes: list[str] = field(default_factory=list)
    advertised_date: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "TenderMatch":
        return TenderMatch(**data)
