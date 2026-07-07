"""Parser for the ePerolehan "Notis Sebut Harga / Tender" public notice board.

The page is server-rendered (PrimeFaces/JSF). The default view already shows
the "DIIKLANKAN" (Advertised) tab - the first tab in the results panel - with
a table of currently open tenders. No login or form submission is required.

The list view does not include a unique tender reference number or a MOF
field code, so a stable id is generated from the row's own text.
"""

from bs4 import BeautifulSoup

from ..models import TenderListing
from ._util import make_stable_ref


def parse_eperolehan(html: str, source_id: str = "eperolehan") -> list[TenderListing]:
    soup = BeautifulSoup(html, "html.parser")

    tabs_container = soup.find("div", class_="ui-tabs")
    if tabs_container is None:
        return []

    first_panel = tabs_container.find("div", class_="ui-tabs-panel")
    if first_panel is None:
        return []

    rows = first_panel.select("tbody tr[data-ri]")

    listings = []
    for row in rows:
        cells = row.find_all("td", recursive=False)
        if len(cells) < 4:
            continue

        title = cells[0].get_text(strip=True)
        agency = cells[1].get_text(strip=True)
        advertised_date = cells[2].get_text(strip=True)
        closing_date = cells[3].get_text(strip=True)

        if not title:
            continue

        listings.append(
            TenderListing(
                source_id=source_id,
                tender_ref=make_stable_ref("eperolehan", title, agency, advertised_date, closing_date),
                title=title,
                agency=agency,
                advertised_date=advertised_date or None,
                closing_date=closing_date or None,
                mof_code=None,
                detail_url=None,
            )
        )

    return listings
