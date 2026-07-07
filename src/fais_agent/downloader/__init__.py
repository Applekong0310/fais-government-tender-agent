"""Document downloading: fetches or flags-for-manual-review per tender listing."""

from .models import (
    STATUS_DOWNLOADED,
    STATUS_FAILED,
    STATUS_MANUAL_REVIEW_NEEDED,
    DownloadRecord,
)
from .service import (
    process_listing,
    process_listings,
    process_monitor_results,
)

__all__ = [
    "DownloadRecord",
    "STATUS_DOWNLOADED",
    "STATUS_FAILED",
    "STATUS_MANUAL_REVIEW_NEEDED",
    "process_listing",
    "process_listings",
    "process_monitor_results",
]
