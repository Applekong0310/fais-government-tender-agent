"""Manual Review AI assistant: predicts relevance before a document exists,
and analyzes the real document once you've manually downloaded it.
"""

from .engine import analyze_text, build_dossier
from .models import DocumentAnalysis, ManualReviewDossier, PredictedMofCode
from .pdf_extract import extract_text
from .service import analyze_uploaded_pdf, generate_manual_review_dossiers
from .storage import load_dossiers, save_analysis, save_dossiers

__all__ = [
    "build_dossier",
    "analyze_text",
    "ManualReviewDossier",
    "DocumentAnalysis",
    "PredictedMofCode",
    "extract_text",
    "generate_manual_review_dossiers",
    "analyze_uploaded_pdf",
    "load_dossiers",
    "save_dossiers",
    "save_analysis",
]
