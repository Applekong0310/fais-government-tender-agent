"""HTTP fetching for document downloads.

Same rules as the monitor's fetcher: GET/POST to public pages and endpoints
only, no login, no session/auth bypass - only what an anonymous visitor's
browser would do.
"""

import re

import requests

USER_AGENT = "FAIS-Government-Tender-Agent/0.1 (+apple.vanzoasia@gmail.com; public tender monitoring)"
REQUEST_TIMEOUT_SECONDS = 30


def _extract_csrf_token(html: str) -> str:
    match = re.search(r'name="csrf-token" content="([^"]+)"', html)
    if not match:
        raise RuntimeError("Could not find CSRF token on page")
    return match.group(1)


def fetch_myprocurement_summary_pdf(
    detail_url: str, internal_id: int, generate_pdf_url: str
) -> bytes:
    """Downloads MyProcurement's public, auto-generated PDF summary of a
    tender's detail page (the only document a public, unauthenticated
    visitor can obtain - the original tender specification documents
    require a logged-in supplier account, which this project does not do).
    """
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    page_response = session.get(detail_url, timeout=REQUEST_TIMEOUT_SECONDS)
    page_response.raise_for_status()
    token = _extract_csrf_token(page_response.text)

    response = session.post(
        generate_pdf_url,
        json={
            "ids": [internal_id],
            "type": "advertisements",
            "category": "tender",
            "archive": False,
        },
        headers={"X-CSRF-TOKEN": token, "Accept": "application/pdf"},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.content
