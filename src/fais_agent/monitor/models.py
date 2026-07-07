"""Data structures for tender listings discovered by the monitor."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TenderListing:
    """A single tender posting found on a source website.

    Not every source exposes every field (e.g. ePerolehan's public list view
    does not show a MOF field code or a direct detail-page link), so several
    fields are optional.
    """

    source_id: str
    tender_ref: str
    title: str
    agency: str
    advertised_date: str | None = None
    closing_date: str | None = None
    mof_code: str | None = None
    detail_url: str | None = None
    internal_id: int | None = None
    category: str | None = None
