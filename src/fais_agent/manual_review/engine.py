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

A third piece, build_requirements_checklist(), layers a bid-readiness
checklist (CIDB/ISO/presentation/company profile/bank guarantee/past
experience/technical proposal, plus an estimated budget) on top of either
job - "Need X?" is a keyword detection against whatever text is available,
so a "No" means "not detected yet", not a confirmed absence.

A fourth piece, assess_readiness(), cross-references that checklist against
our knowledge/ documents (src/fais_agent/knowledge/) to turn "does the
tender need X?" into "are we ready for X?".
"""

import re

from ..knowledge.models import EMPTY_KNOWLEDGE_BASE, CompanyKnowledgeBase
from ..matcher.relevance import TenderRelevance
from ..profile.models import Capability, MofCode
from .models import (
    DocumentAnalysis,
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)

TITLE_PROBABILITY_FLOOR = 5  # a title alone rarely rules something out completely
TITLE_PROBABILITY_BASE = 15
TITLE_PROBABILITY_PER_HIT = 15
TITLE_PROBABILITY_MAX = 80  # a guess from the title alone should never claim near-certainty

DOCUMENT_PROBABILITY_FLOOR = 5
DOCUMENT_PROBABILITY_BASE = 25
DOCUMENT_PROBABILITY_PER_HIT = 12
DOCUMENT_PROBABILITY_MAX = 95
DOCUMENT_PROBABILITY_EXACT_CODE_FOUND = 97

# Generic Malaysian government tender requirement terms - not MOF-code-
# specific, so kept here rather than in a per-code YAML file like
# tender_keywords.yaml. Titles almost never mention these (they're short
# one-liners); real tender documents usually do.
REQUIREMENT_KEYWORDS: dict[str, list[str]] = {
    "needs_cidb": ["cidb"],
    "needs_iso": ["iso 9001", "iso9001", "iso 14001", "mssms"],
    "needs_presentation": ["presentation", "pembentangan", "taklimat teknikal"],
    "needs_company_profile": ["company profile", "profil syarikat"],
    "needs_bank_guarantee": ["bank guarantee", "jaminan bank", "performance bond"],
    "needs_past_experience": ["past experience", "pengalaman lepas", "track record", "pengalaman kerja"],
    "needs_technical_proposal": ["technical proposal", "cadangan teknikal", "technical submission"],
}
REQUIREMENT_LABELS: dict[str, str] = {
    "needs_cidb": "CIDB registration",
    "needs_iso": "ISO certification",
    "needs_presentation": "Presentation",
    "needs_company_profile": "Company profile",
    "needs_bank_guarantee": "Bank guarantee",
    "needs_past_experience": "Past experience",
    "needs_technical_proposal": "Technical proposal",
}
BUDGET_PATTERN = re.compile(r"RM\s?[\d][\d,]*(?:\.\d{1,2})?", re.IGNORECASE)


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


def _extract_budget(text: str) -> str | None:
    match = BUDGET_PATTERN.search(text)
    return match.group(0) if match else None


def build_requirements_checklist(haystack: str, winning_probability: int) -> RequirementsChecklist:
    """Detects bid-readiness requirements via keyword search against
    whatever text is available. winning_probability is supplied by the
    caller (Phase 6's opportunity_score when a full tender listing/scorer
    context is available; a fallback estimate otherwise) - this function
    stays a pure text-in/checklist-out helper so it's usable from both the
    pre-PDF dossier and the post-PDF document analysis.
    """
    lower = haystack.lower()
    flags = {field: any(kw in lower for kw in keywords) for field, keywords in REQUIREMENT_KEYWORDS.items()}
    budget = _extract_budget(haystack)

    required_labels = [REQUIREMENT_LABELS[field] for field, present in flags.items() if present]
    summary = (
        f"Detected requirement(s): {', '.join(required_labels)}. Confirm against the real "
        "document before relying on this."
        if required_labels
        else "No CIDB/ISO/presentation/company profile/bank guarantee/past experience/"
        "technical proposal requirement detected yet - confirm manually against the real document."
    )

    return RequirementsChecklist(
        budget=budget,
        winning_probability=winning_probability,
        summary=summary,
        **flags,
    )


def assess_readiness(
    checklist: RequirementsChecklist, knowledge_base: CompanyKnowledgeBase
) -> TenderReadiness:
    """Cross-references what this tender needs against what knowledge/
    documents we actually have. *_ready is trivially True for anything the
    tender doesn't need - nothing to be ready for. Presentation and
    technical proposal have no matching knowledge/ document category, so a
    "need" there becomes a reminder to prepare something fresh, not a gap
    in our records.
    """
    cidb_ready = (not checklist.needs_cidb) or knowledge_base.cidb_certificates.has_documents
    iso_ready = (not checklist.needs_iso) or knowledge_base.iso_certificates.has_documents
    bank_guarantee_ready = (not checklist.needs_bank_guarantee) or knowledge_base.financial.has_documents
    past_experience_ready = (
        not checklist.needs_past_experience
    ) or knowledge_base.past_projects.has_documents
    company_profile_ready = (
        not checklist.needs_company_profile
    ) or knowledge_base.company_profile.has_documents

    gaps = []
    if checklist.needs_cidb and not cidb_ready:
        gaps.append("CIDB certificate required, but none found in knowledge/certificates/cidb/.")
    if checklist.needs_iso and not iso_ready:
        gaps.append("ISO certification required, but none found in knowledge/certificates/iso/.")
    if checklist.needs_bank_guarantee and not bank_guarantee_ready:
        gaps.append(
            "Bank guarantee/financial documents required, but none found in knowledge/financial/."
        )
    if checklist.needs_past_experience and not past_experience_ready:
        gaps.append(
            "Past experience evidence required, but none found in knowledge/past_projects/."
        )
    if checklist.needs_company_profile and not company_profile_ready:
        gaps.append(
            "Company profile document required, but none found in knowledge/company_profile/."
        )

    reminders = []
    if checklist.needs_presentation:
        reminders.append(
            "Presentation required - not tracked in the knowledge base; prepare fresh."
        )
    if checklist.needs_technical_proposal:
        reminders.append(
            "Technical proposal required - not tracked in the knowledge base; prepare fresh."
        )

    # Percentage of what THIS tender actually needs (out of the five
    # document-backed categories) that we're ready for - 100% when nothing
    # is needed, not when the knowledge base happens to be fully populated.
    tracked = [
        (checklist.needs_cidb, cidb_ready),
        (checklist.needs_iso, iso_ready),
        (checklist.needs_bank_guarantee, bank_guarantee_ready),
        (checklist.needs_past_experience, past_experience_ready),
        (checklist.needs_company_profile, company_profile_ready),
    ]
    needed = [ready for is_needed, ready in tracked if is_needed]
    readiness_percentage = round(100 * sum(needed) / len(needed)) if needed else 100

    return TenderReadiness(
        cidb_ready=cidb_ready,
        cidb_evidence=knowledge_base.cidb_certificates.files,
        iso_ready=iso_ready,
        iso_evidence=knowledge_base.iso_certificates.files,
        bank_guarantee_ready=bank_guarantee_ready,
        financial_evidence=knowledge_base.financial.files,
        past_experience_ready=past_experience_ready,
        past_experience_evidence=knowledge_base.past_projects.files,
        company_profile_ready=company_profile_ready,
        company_profile_evidence=knowledge_base.company_profile.files,
        readiness_percentage=readiness_percentage,
        overall_ready=not gaps,
        gaps=gaps,
        reminders=reminders,
    )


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
    winning_probability: int | None = None,
    knowledge_base: CompanyKnowledgeBase | None = None,
    closing_date: str | None = None,
    recommended_action: str | None = None,
    relevance: TenderRelevance | None = None,
) -> ManualReviewDossier:
    """winning_probability should be Phase 6's real opportunity_score for
    this tender when the caller has a full TenderListing (and so can run it
    through the matcher/scorer) - see reporter/service.py and
    manual_review/service.py. Falls back to this function's own
    title-based match probability when the caller doesn't have that
    context (e.g. calling build_dossier() directly/in tests).

    closing_date/recommended_action are likewise Phase 6's own OpportunityScore
    fields, passed through by the same callers for the same reason (the
    Telegram Notification Assistant's Top 5 Manual Review summary needs
    both) - left None when no scorer context is available.

    knowledge_base should be a real load_knowledge_base() snapshot when the
    caller has one; falls back to EMPTY_KNOWLEDGE_BASE (an in-memory
    constant, not a disk read) so this function stays a pure text-in
    helper usable without any knowledge/ setup.
    """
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

    checklist = build_requirements_checklist(
        haystack, probability if winning_probability is None else winning_probability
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
        checklist=checklist,
        readiness=assess_readiness(checklist, knowledge_base or EMPTY_KNOWLEDGE_BASE),
        closing_date=closing_date,
        recommended_action=recommended_action,
        relevance=relevance,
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
    winning_probability: int | None = None,
    knowledge_base: CompanyKnowledgeBase | None = None,
) -> DocumentAnalysis:
    """winning_probability should be the tender's Phase 6 opportunity_score
    carried over from its ManualReviewDossier (looked up by tender_ref) when
    the caller has one - the document doesn't change the tender's category/
    closing date/agency, only our confidence in the MOF match. Falls back to
    this function's own refined_match_probability when no dossier context
    is available.

    knowledge_base falls back to EMPTY_KNOWLEDGE_BASE (see build_dossier)
    when the caller doesn't supply a real load_knowledge_base() snapshot.
    """
    knowledge_base = knowledge_base or EMPTY_KNOWLEDGE_BASE
    our_codes_by_code = {code.code: code for code in our_mof_codes}
    haystack = text.lower()

    if not text.strip():
        empty_checklist = build_requirements_checklist(
            "", 0 if winning_probability is None else winning_probability
        )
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
            checklist=empty_checklist,
            readiness=assess_readiness(empty_checklist, knowledge_base),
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

    checklist = build_requirements_checklist(
        text, probability if winning_probability is None else winning_probability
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
        checklist=checklist,
        readiness=assess_readiness(checklist, knowledge_base),
    )
