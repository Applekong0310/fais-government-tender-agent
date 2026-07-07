"""Data structures for document download results."""

from dataclasses import asdict, dataclass

# Allowed values for DownloadRecord.document_download_status
STATUS_DOWNLOADED = "downloaded"
STATUS_MANUAL_REVIEW_NEEDED = "manual_review_needed"
STATUS_FAILED = "failed"


@dataclass(frozen=True)
class DownloadRecord:
    """Metadata saved for every tender we attempt to get a document for -
    whether that succeeds, fails, or needs a human to check it manually.
    """

    source_id: str
    tender_ref: str
    title: str
    document_download_status: str
    detail_url: str | None = None
    document_path: str | None = None
    document_type: str | None = None
    error_message: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "DownloadRecord":
        return DownloadRecord(**data)
