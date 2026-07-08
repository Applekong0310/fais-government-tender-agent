"""Core analysis logic for the Manual Review AI assistant.

Two related but distinct jobs:

1. PREDICT (build_dossier) - before any document exists, estimate relevance
   from the tender's title/agency text alone (whatever we already scraped).
   Always a rough estimate - the real document may say something completely
   different, so probabilities here are capped well below "certain".

2. ANALYZE (analyze_text) - once a human has manually downloaded the real
   tender document and handed it to us as a PDF, read its actual text and
   give a much more confident assessment. Finding one of our own MOF codes
   literally printed in the document is treated as near-certain; keyword
   hits in the full document text are more trustworthy than keyword hits in
   a bare title, so they score higher too.

Both re-use the same keyword/capability matching approach as Phases 5 and 6,
just framed as a probability/estimate rather than a pass/fail match.
"""

from ..profile.models import Capability, MofCode
from .models import DocumentAnalysis, ManualReviewDossier, PredictedMofCode

TITLE_PROBABILITY_FLOOR = 5  # a title alone rarely rules something out completely
TITLE_PROBABILITY_BASE = 15
TITLE_PROBABILITY_PER_HIT = 15
TITLE_PROBABILITY_MAX = 80  # a guess from the title alone should never claim near-certainty

DOCUMENT_PROBABILITY_FLOOR = 5
DOCUMENT_PROBABILITY_BASE = 25
DOCUMENT_PROBABILITY_PER_HIT = 12
DOCUMENT_PROBABILITY_MAX = 95
DOCUMENT_PROBABILITY_EXACT_CODE_FOUND = 97


def _predict_mof_codes(
    haystack: str, keyword_map: dict[str, list[str]], our_codes_by_code: dict[str, MofCode]
) -> list[PredictedMofCode]:
    predictions = []
    for code, keywords in keyword_map.items():
        hits = [kw for kw in keywords if kw.lower() in haystack]
        if not hits:
            continue
        mof = our_codes_by_code.get(code)
        predictions.append(
            PredictedMofCode(
                code=code,
                description=mof.description if mof else "(description unavailable)",
                keyword_hits=hits,
            )
        )
    predictions.sort(key=lambda p: len(p.keyword_hits), reverse=True)
    return predictions


def _predict_capabilities(haystack: str, capabilities: list[Capability]) -> list[str]:
    return [c.name for c in capabilities if c.name.lower() in haystack]


def _total_keyword_hits(predictions: list[PredictedMofCode]) -> int:
    return sum(len(p.keyword_hits) for p in predictions)


def _download_instructions(
    source_id: str, title: str, agency: str, detail_url: str | None
) -> str:
    if source_id == "eperolehan":
        return (
            "Go to https://www.eperolehan.gov.my/quotation-tender-notice, make sure the "
            f'"DIIKLANKAN" tab is selected, and search for the tender titled "{title}" '
            f'from "{agency}". Click the download icon (Muat Turun Dokumen Tawaran '
            "Sebut Harga / Tender) next to it. Viewing the notice board needs no login, "
            "but the actual document download may require a registered ePerolehan "
            "supplier account."
        )
    if source_id == "myprocurement":
        link = detail_url or "the tender's page on myprocurement.treasury.gov.my"
        return (
            f"Open {link} in a browser and look for a document/attachment download "
            "link on the page. If none is shown publicly, the original tender "
            "document likely requires a registered MyProcurement supplier account."
        )
    return (
        f'Visit {detail_url or "the source website"} and locate the tender titled '
        f'"{title}" from "{agency}" to find its document download option.'
    )


def build_dossier(
    source_id: str,
    tender_ref: str,
    title: str,
    agency: str,
    detail_url: str | None,
    why_manual_review: str,
    our_mof_codes: list[MofCode],
    capabilities: list[Capability],
    keyword_map: dict[str, list[str]],
) -> ManualReviewDossier:
    our_codes_by_code = {code.code: code for code in our_mof_codes}
    haystack = f"{title} {agency}".lower()

    predicted_codes = _predict_mof_codes(haystack, keyword_map, our_codes_by_code)
    predicted_capabilities = _predict_capabilities(haystack, capabilities)

    hits = _total_keyword_hits(predicted_codes)
    probability = (
        min(TITLE_PROBABILITY_MAX, TITLE_PROBABILITY_BASE + TITLE_PROBABILITY_PER_HIT * hits)
        if hits
        else TITLE_PROBABILITY_FLOOR
    )

    return ManualReviewDossier(
        source_id=source_id,
        tender_ref=tender_ref,
        title=title,
        agency=agency,
        detail_url=detail_url,
        why_manual_review=why_manual_review,
        predicted_match_probability=probability,
        predicted_mof_codes=predicted_codes,
        predicted_capabilities=predicted_capabilities,
        download_instructions=_download_instructions(source_id, title, agency, detail_url),
    )


def analyze_text(
    text: str,
    our_mof_codes: list[MofCode],
    capabilities: list[Capability],
    keyword_map: dict[str, list[str]],
    tender_ref: str | None,
    source_id: str | None,
    title: str | None,
    pdf_path: str,
) -> DocumentAnalysis:
    our_codes_by_code = {code.code: code for code in our_mof_codes}
    haystack = text.lower()

    if not text.strip():
        return DocumentAnalysis(
            tender_ref=tender_ref,
            source_id=source_id,
            title=title,
            pdf_path=pdf_path,
            extractable_text_found=False,
            text_length=0,
            found_mof_codes=[],
            found_capabilities=[],
            refined_match_probability=0,
            summary=(
                "No readable text could be extracted from this PDF - it may be a "
                "scanned image rather than real text. Please read it manually."
            ),
        )

    # Our own registered MOF codes literally printed in the document (e.g.
    # "Kod Bidang: 221305") are the strongest possible signal - far more
    # reliable than a keyword guess.
    exact_codes_found = [
        PredictedMofCode(code=code.code, description=code.description, keyword_hits=[code.code])
        for code in our_mof_codes
        if code.code in text
    ]
    exact_code_values = {p.code for p in exact_codes_found}

    keyword_codes_found = _predict_mof_codes(haystack, keyword_map, our_codes_by_code)
    found_codes = exact_codes_found + [
        p for p in keyword_codes_found if p.code not in exact_code_values
    ]
    found_capabilities = _predict_capabilities(haystack, capabilities)

    if exact_codes_found:
        probability = DOCUMENT_PROBABILITY_EXACT_CODE_FOUND
        codes_text = ", ".join(f"{p.code} ({p.description})" for p in exact_codes_found)
        summary = (
            f"Found our own registered MOF code(s) explicitly stated in the document: "
            f"{codes_text}. This is a strong, direct match."
        )
    else:
        hits = _total_keyword_hits(keyword_codes_found)
        probability = (
            min(
                DOCUMENT_PROBABILITY_MAX,
                DOCUMENT_PROBABILITY_BASE + DOCUMENT_PROBABILITY_PER_HIT * hits,
            )
            if hits
            else DOCUMENT_PROBABILITY_FLOOR
        )
        if keyword_codes_found:
            top = keyword_codes_found[0]
            summary = (
                f"No exact MOF code of ours was printed in the document, but its wording "
                f"relates to MOF code {top.code} ({top.description}) based on "
                f"{len(top.keyword_hits)} keyword match(es)."
            )
        else:
            summary = (
                "No sign of our registered MOF codes or capability keywords was found in "
                "this document's text. It is likely not relevant to our services."
            )

    return DocumentAnalysis(
        tender_ref=tender_ref,
        source_id=source_id,
        title=title,
        pdf_path=pdf_path,
        extractable_text_found=True,
        text_length=len(text),
        found_mof_codes=found_codes,
        found_capabilities=found_capabilities,
        refined_match_probability=probability,
        summary=summary,
    )
