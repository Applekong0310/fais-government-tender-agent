"""Manual Review AI assistant: predicts relevance before a document exists,
and analyzes the real document once you've manually downloaded it.
"""

from .engine import analyze_text, assess_readiness, build_dossier, build_requirements_checklist
from .models import (
    DocumentAnalysis,
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)
from .pdf_extract import extract_text
from .service import analyze_uploaded_pdf, generate_manual_review_dossiers
from .storage import load_dossiers, save_analysis, save_dossiers

__all__ = [
    "build_dossier",
    "build_requirements_checklist",
    "assess_readiness",
    "analyze_text",
    "ManualReviewDossier",
    "DocumentAnalysis",
    "PredictedMofCode",
    "RequirementsChecklist",
    "TenderReadiness",
    "extract_text",
    "generate_manual_review_dossiers",
    "analyze_uploaded_pdf",
    "load_dossiers",
    "save_dossiers",
    "save_analysis",
]
