"""Data structures for the Manual Review AI assistant."""

from dataclasses import asdict, dataclass, field

from ..matcher.relevance import TenderRelevance


@dataclass(frozen=True)
class PredictedMofCode:
    code: str
    description: str
    keyword_hits: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RequirementsChecklist:
    """A bid-readiness checklist for one tender: what's likely required to
    submit, and our estimated chance of winning it. Detected via keyword
    search against whatever text is available (title/agency pre-PDF, the
    real document post-PDF) - a "No" here means "not detected yet", not a
    confirmed absence, so always confirm manually before skipping a step.
    """

    budget: str | None
    needs_cidb: bool
    needs_iso: bool
    needs_presentation: bool
    needs_company_profile: bool
    needs_bank_guarantee: bool
    needs_past_experience: bool
    needs_technical_proposal: bool
    winning_probability: int
    summary: str

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "RequirementsChecklist":
        return RequirementsChecklist(**data)


@dataclass(frozen=True)
class TenderReadiness:
    """Cross-references a RequirementsChecklist's "does the tender need X?"
    against our knowledge/ documents' "do we actually HAVE X?" - turns a
    requirement detector into a real go/no-go readiness check.

    *_ready is trivially True when the tender doesn't need that item at all
    (nothing to be ready for). Presentation and technical proposal aren't
    backed by a knowledge/ document category, so they show up in
    "reminders" (things to prepare) rather than "gaps" (evidence we're
    missing) - a missing presentation isn't a document gap.

    readiness_percentage is the share of what this SPECIFIC tender actually
    needs (out of CIDB/ISO/bank guarantee/past experience/company profile)
    that we're ready for - 100% when the tender needs none of them (nothing
    to be short on), not when our knowledge base happens to be fully
    populated.
    """

    cidb_ready: bool
    cidb_evidence: list[str]
    iso_ready: bool
    iso_evidence: list[str]
    bank_guarantee_ready: bool
    financial_evidence: list[str]
    past_experience_ready: bool
    past_experience_evidence: list[str]
    company_profile_ready: bool
    company_profile_evidence: list[str]
    overall_ready: bool
    readiness_percentage: int
    gaps: list[str]
    reminders: list[str]

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "TenderReadiness":
        return TenderReadiness(**data)


@dataclass(frozen=True)
class ManualReviewDossier:
    """Everything we can tell the user about a manual-review tender BEFORE
    they've downloaded its actual document - built from title/agency text
    alone, so every prediction here is an estimate, not a confirmed fact.
    """

    source_id: str
    tender_ref: str
    title: str
    agency: str
    detail_url: str | None
    why_manual_review: str
    predicted_match_probability: int
    predicted_mof_codes: list[PredictedMofCode]
    predicted_capabilities: list[str]
    download_instructions: str
    checklist: RequirementsChecklist
    readiness: TenderReadiness
    closing_date: str | None = None
    recommended_action: str | None = None
    relevance: TenderRelevance | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "ManualReviewDossier":
        codes = [PredictedMofCode(**c) for c in data.get("predicted_mof_codes", [])]
        checklist = data.get("checklist")
        if isinstance(checklist, dict):
            checklist = RequirementsChecklist(**checklist)
        readiness = data.get("readiness")
        if isinstance(readiness, dict):
            readiness = TenderReadiness(**readiness)
        relevance = data.get("relevance")
        if isinstance(relevance, dict):
            relevance = TenderRelevance(**relevance)
        return ManualReviewDossier(
            **{
                **data,
                "predicted_mof_codes": codes,
                "checklist": checklist,
                "readiness": readiness,
                "relevance": relevance,
            }
        )


@dataclass(frozen=True)
class DocumentAnalysis:
    """The result of automatically reading an uploaded tender PDF's text -
    much more confident than a ManualReviewDossier since it's based on the
    real document, not just a title guess.
    """

    tender_ref: str | None
    source_id: str | None
    title: str | None
    pdf_path: str
    extractable_text_found: bool
    text_length: int
    found_mof_codes: list[PredictedMofCode]
    found_capabilities: list[str]
    refined_match_probability: int
    summary: str
    checklist: RequirementsChecklist
    readiness: TenderReadiness

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "DocumentAnalysis":
        codes = [PredictedMofCode(**c) for c in data.get("found_mof_codes", [])]
        checklist = data.get("checklist")
        if isinstance(checklist, dict):
            checklist = RequirementsChecklist(**checklist)
        readiness = data.get("readiness")
        if isinstance(readiness, dict):
            readiness = TenderReadiness(**readiness)
        return DocumentAnalysis(
            **{
                **data,
                "found_mof_codes": codes,
                "checklist": checklist,
                "readiness": readiness,
            }
        )
