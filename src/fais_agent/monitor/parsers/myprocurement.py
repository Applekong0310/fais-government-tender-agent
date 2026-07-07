"""Parser for MyProcurement's public tender-fetch JSON endpoint.

The page's own JavaScript calls GET /procurements/fetch (using a CSRF token
taken from the public page itself - no login involved) and injects the
returned "html" field into the page. This parser takes that HTML fragment
(one page of results) and extracts each tender card.
"""

import re

from bs4 import BeautifulSoup

from ..models import TenderListing
from ._util import make_stable_ref

_INTERNAL_ID_PATTERN = re.compile(r"select-procurement',\s*\{\s*id:\s*(\d+)")


def _extract_field_pairs(card) -> dict[str, str]:
    fields = {}
    for row in card.select("div.mt-2"):
        children = row.find_all("div", recursive=False)
        if len(children) != 2:
            continue
        label = children[0].get_text(strip=True).rstrip(":")
        value = children[1].get_text(strip=True)
        fields[label] = value
    return fields


def _extract_tender_no(card) -> str | None:
    span = card.find("span", string=lambda s: bool(s) and "No. Tender" in s)
    if span is None or span.parent is None:
        return None
    text = span.parent.get_text(" ", strip=True)
    value = text.replace("No. Tender", "", 1).lstrip(": ").strip()
    return value or None


def _extract_advertised_date(card) -> str | None:
    div = card.find("div", class_="bg-primary/20")
    if div is None:
        return None
    text = div.get_text(" ", strip=True)
    if ":" in text:
        return text.split(":", 1)[1].strip()
    return None


def _extract_internal_id(card) -> int | None:
    match = _INTERNAL_ID_PATTERN.search(str(card))
    return int(match.group(1)) if match else None


def parse_myprocurement(fragment_html: str, source_id: str = "myprocurement") -> list[TenderListing]:
    soup = BeautifulSoup(fragment_html, "html.parser")
    cards = soup.find_all("div", class_="rounded-xl")

    listings = []
    for card in cards:
        title_link = card.select_one("div.text-primary a")
        if title_link is None:
            continue

        title = title_link.get_text(strip=True)
        detail_url = title_link.get("href")

        tender_no = _extract_tender_no(card)
        advertised_date = _extract_advertised_date(card)
        internal_id = _extract_internal_id(card)
        fields = _extract_field_pairs(card)

        agency = fields.get("Agensi") or fields.get("Kementerian") or ""
        mof_code = fields.get("Kod Bidang") or None
        closing_date = fields.get("Tarikh Tutup Pelawaan") or None
        category = fields.get("Kategori Perolehan") or None

        if tender_no:
            tender_ref = f"myprocurement:{tender_no}"
        else:
            tender_ref = make_stable_ref(
                "myprocurement", title, agency, advertised_date or "", closing_date or ""
            )

        listings.append(
            TenderListing(
                source_id=source_id,
                tender_ref=tender_ref,
                title=title,
                agency=agency,
                advertised_date=advertised_date,
                closing_date=closing_date,
                mof_code=mof_code,
                detail_url=detail_url,
                internal_id=internal_id,
                category=category,
            )
        )

    return listings
