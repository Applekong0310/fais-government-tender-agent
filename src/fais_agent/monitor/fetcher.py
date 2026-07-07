"""HTTP fetching for tender sources.

Rules followed here (per project policy): GET requests only, no login, no
session/auth bypass, only public pages/endpoints that a normal anonymous
visitor's browser would load.
"""

import re
import time

import requests

USER_AGENT = "FAIS-Government-Tender-Agent/0.1 (+apple.vanzoasia@gmail.com; public tender monitoring)"
REQUEST_TIMEOUT_SECONDS = 30
PAGE_DELAY_SECONDS = 0.5


def fetch_html(url: str) -> str:
    """Fetch a single public page and return its raw HTML."""
    response = requests.get(
        url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT_SECONDS
    )
    response.raise_for_status()
    return response.text


def fetch_myprocurement_fragments(
    page_url: str,
    api_url: str,
    max_pages: int = 1,
    items_per_page: int = 20,
) -> list[str]:
    """Fetch one or more pages of MyProcurement's tender listing fragments.

    Loads the public page first to obtain the CSRF token embedded in it
    (the same token the page's own JavaScript uses), then calls the public
    JSON endpoint - exactly what an anonymous visitor's browser does.
    """
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    page_response = session.get(page_url, timeout=REQUEST_TIMEOUT_SECONDS)
    page_response.raise_for_status()

    match = re.search(r'name="csrf-token" content="([^"]+)"', page_response.text)
    if not match:
        raise RuntimeError(f"Could not find CSRF token on page: {page_url}")
    token = match.group(1)

    fragments = []
    for page_num in range(1, max_pages + 1):
        response = session.get(
            api_url,
            params={
                "type": "advertisements",
                "category": "tender",
                "itemsPerPage": items_per_page,
                "page": page_num,
            },
            headers={
                "Accept": "application/json",
                "X-CSRF-TOKEN": token,
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()
        fragments.append(data["html"])

        if page_num >= data.get("lastPage", page_num):
            break
        time.sleep(PAGE_DELAY_SECONDS)

    return fragments
