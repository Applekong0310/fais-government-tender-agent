"""Site-specific parsers. Each takes raw HTML and returns TenderListing objects."""

from .eperolehan import parse_eperolehan
from .myprocurement import parse_myprocurement

PARSERS = {
    "eperolehan_notice_board": parse_eperolehan,
    "myprocurement_ajax": parse_myprocurement,
}

__all__ = ["parse_eperolehan", "parse_myprocurement", "PARSERS"]
