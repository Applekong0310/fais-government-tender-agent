"""Auto-ingestion pipeline for manually downloaded tender documents.

Workflow: a Manual Review alert (see notifier/formatter.py) tells the user
to download a tender's documents (RFQ, BQ/BOQ, Specification, Terms &
Conditions) and drop them into uploads/<Agency Name>/. This module scans
that folder, matches each subfolder back to the open Manual Review dossier
it belongs to (by agency name), and runs the combined text of every file
found through the same analyze_text() used by the manual
analyze_uploaded_pdf() workflow - so dropping files in a folder gets the
same MOF/CIDB/ISO check, requirements checklist, and winning-probability
refinement as the one-file-at-a-time command, just automatic.

Ambiguity is never guessed away: if an agency name matches more than one
currently-open Manual Review tender, that folder is skipped with a clear
explanation, and analyze_uploaded_pdf(path, tender_ref=...) remains the
correct manual fallback for it.
"""

import shutil
from dataclasses import dataclass
from pathlib import Path

from ..knowledge import DEFAULT_KNOWLEDGE_DIR, load_knowledge_base
from ..profile import load_capabilities, load_mof_codes, load_tender_keywords
from . import storage
from .engine import analyze_text
from .models import DocumentAnalysis, ManualReviewDossier
from .pdf_extract import extract_text

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_UPLOADS_DIR = PROJECT_ROOT / "uploads"
PROCESSED_SUBFOLDER_NAME = "_processed"

STATUS_PROCESSED = "processed"
STATUS_SKIPPED_NO_MATCH = "skipped_no_match"
STATUS_SKIPPED_AMBIGUOUS = "skipped_ambiguous"

# Characters not allowed in a Windows folder name, plus a few that are just
# awkward to type/read in a path - replaced with a space then collapsed.
_UNSAFE_FOLDER_CHARS = '\\/:*?"<>|'


def sanitize_agency_folder_name(agency: str) -> str:
    """Turns a raw agency name into the exact folder name a Manual Review
    alert tells the user to create under uploads/ - the SAME function is
    used to build that instruction (notifier/formatter.py) and to match
    folders back to dossiers here, so the two can never drift apart.
    """
    cleaned = "".join(" " if ch in _UNSAFE_FOLDER_CHARS else ch for ch in agency)
    return " ".join(cleaned.split()).strip(" .")


@dataclass(frozen=True)
class UploadProcessingResult:
    folder_name: str
    status: str
    detail: str
    tender_ref: str | None = None
    analysis: DocumentAnalysis | None = None


def _matching_dossiers(folder_name: str, dossiers: list[ManualReviewDossier]) -> list[ManualReviewDossier]:
    return [d for d in dossiers if sanitize_agency_folder_name(d.agency) == folder_name]


def _files_to_process(folder: Path) -> list[Path]:
    return sorted(
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() == ".pdf"
    )


def process_uploads_folder(
    uploads_dir: Path = DEFAULT_UPLOADS_DIR,
    dossiers_path: Path = storage.DEFAULT_DOSSIERS_PATH,
    analyses_dir: Path = storage.DEFAULT_ANALYSES_DIR,
    knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR,
) -> list[UploadProcessingResult]:
    """Scans uploads_dir for agency subfolders containing PDF files, matches
    each one to the open Manual Review dossier it belongs to, and analyzes
    the combined text of every file found - same result type
    (DocumentAnalysis) and same storage location as the manual
    analyze_uploaded_pdf() workflow, just triggered automatically instead
    of one file at a time.

    Returns [] if uploads_dir doesn't exist yet (nothing to do - not an
    error, most days nobody has dropped anything new).
    """
    if not uploads_dir.exists():
        return []

    dossiers = storage.load_dossiers(dossiers_path)
    our_mof_codes = load_mof_codes()
    capabilities = load_capabilities()
    keyword_map = load_tender_keywords()
    knowledge_base = load_knowledge_base(knowledge_dir)

    results = []
    for folder in sorted(uploads_dir.iterdir()):
        if not folder.is_dir() or folder.name == PROCESSED_SUBFOLDER_NAME:
            continue

        files = _files_to_process(folder)
        if not files:
            continue

        matching = _matching_dossiers(folder.name, dossiers)

        if not matching:
            results.append(
                UploadProcessingResult(
                    folder_name=folder.name,
                    status=STATUS_SKIPPED_NO_MATCH,
                    detail=(
                        f"No open Manual Review tender found for agency '{folder.name}' - "
                        "the tender may have already closed or been handled. Files were left "
                        "in place."
                    ),
                )
            )
            continue

        if len(matching) > 1:
            refs = ", ".join(d.tender_ref for d in matching)
            results.append(
                UploadProcessingResult(
                    folder_name=folder.name,
                    status=STATUS_SKIPPED_AMBIGUOUS,
                    detail=(
                        f"{len(matching)} open Manual Review tenders found for agency "
                        f"'{folder.name}' ({refs}) - could not tell which one these files "
                        "belong to. Use analyze_uploaded_pdf(path, tender_ref=...) manually "
                        "to disambiguate. Files were left in place."
                    ),
                )
            )
            continue

        dossier = matching[0]
        combined_text = "\n\n".join(filter(None, (_safe_extract(f) for f in files)))

        analysis = analyze_text(
            combined_text,
            our_mof_codes,
            capabilities,
            keyword_map,
            tender_ref=dossier.tender_ref,
            source_id=dossier.source_id,
            title=dossier.title,
            pdf_path=", ".join(f.name for f in files),
            winning_probability=dossier.checklist.winning_probability,
            knowledge_base=knowledge_base,
        )
        storage.save_analysis(analysis, analyses_dir)

        processed_dir = folder / PROCESSED_SUBFOLDER_NAME
        processed_dir.mkdir(exist_ok=True)
        for f in files:
            shutil.move(str(f), str(processed_dir / f.name))

        results.append(
            UploadProcessingResult(
                folder_name=folder.name,
                status=STATUS_PROCESSED,
                detail=f"Processed {len(files)} file(s) for tender {dossier.tender_ref}.",
                tender_ref=dossier.tender_ref,
                analysis=analysis,
            )
        )

    return results


def _safe_extract(pdf_path: Path) -> str:
    """A single unreadable file (corrupt PDF, wrong format) must not block
    the rest of the folder from being analyzed - treated as empty text,
    same "needs manual reading" fallback pdf_extract.extract_text() already
    uses for scanned images with no text layer.
    """
    try:
        return extract_text(pdf_path)
    except ValueError:
        return ""
