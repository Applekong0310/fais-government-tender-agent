"""Data structures for government tender award results."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class AwardResult:
    """One published tender award decision - who won, for how much, and
    where we found it. linked_tender_ref is set when this award could be
    matched back to a tender_ref we previously monitored (Module 1's job;
    None when no link could be made or hasn't been attempted).
    """

    agency: str
    tender_title: str
    winner_company: str
    award_amount: str | None
    award_date: str | None
    source_url: str
    linked_tender_ref: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "AwardResult":
        return AwardResult(**data)
