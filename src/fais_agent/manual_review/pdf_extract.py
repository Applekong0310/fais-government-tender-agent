"""Extracts text from a PDF file for the Manual Review AI assistant."""

from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError


def extract_text(pdf_path: Path) -> str:
    """Returns all extractable text from a PDF.

    Returns "" (not an error) if the file has no extractable text - e.g. a
    scanned image with no real text layer. Callers should treat empty text
    as "needs manual reading", not as a crash.
    """
    try:
        reader = PdfReader(str(pdf_path))
    except (PdfReadError, OSError) as exc:
        raise ValueError(f"Could not read PDF file '{pdf_path}': {exc}") from exc

    return "\n".join(page.extract_text() or "" for page in reader.pages)
