"""Data structures for the company knowledge base - the real supporting
documents (certificates, financials, past project records, etc.) FAIS has
on hand, as opposed to config/'s structured company profile data.
"""

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class KnowledgeCategory:
    """One knowledge/ subfolder and whatever files were found in it."""

    name: str
    path: str
    files: list[str] = field(default_factory=list)

    @property
    def file_count(self) -> int:
        return len(self.files)

    @property
    def has_documents(self) -> bool:
        return len(self.files) > 0

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "KnowledgeCategory":
        return KnowledgeCategory(**data)


@dataclass(frozen=True)
class CompanyKnowledgeBase:
    """A snapshot of what supporting documents currently exist under
    knowledge/, one category per subfolder.
    """

    past_projects: KnowledgeCategory
    portfolio: KnowledgeCategory
    company_profile: KnowledgeCategory
    iso_certificates: KnowledgeCategory
    cidb_certificates: KnowledgeCategory
    financial: KnowledgeCategory
    staff: KnowledgeCategory
    equipment: KnowledgeCategory
    clients: KnowledgeCategory

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "CompanyKnowledgeBase":
        return CompanyKnowledgeBase(
            **{name: KnowledgeCategory(**value) for name, value in data.items()}
        )


def _empty_category(name: str) -> KnowledgeCategory:
    return KnowledgeCategory(name=name, path="", files=[])


# A zero-documents knowledge base - no disk access, just an in-memory
# default. Used when a caller (or a test) hasn't loaded a real one, so
# readiness checks degrade to "nothing on file" rather than crashing.
EMPTY_KNOWLEDGE_BASE = CompanyKnowledgeBase(
    past_projects=_empty_category("past_projects"),
    portfolio=_empty_category("portfolio"),
    company_profile=_empty_category("company_profile"),
    iso_certificates=_empty_category("iso_certificates"),
    cidb_certificates=_empty_category("cidb_certificates"),
    financial=_empty_category("financial"),
    staff=_empty_category("staff"),
    equipment=_empty_category("equipment"),
    clients=_empty_category("clients"),
)
