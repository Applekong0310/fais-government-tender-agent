"""Persists Manual Review AI dossiers and document analyses."""

import json
from pathlib import Path

from .models import DocumentAnalysis, ManualReviewDossier

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DOSSIERS_PATH = PROJECT_ROOT / "data" / "processed" / "manual_review_dossiers.json"
DEFAULT_ANALYSES_DIR = PROJECT_ROOT / "data" / "processed" / "document_analyses"


def save_dossiers(
    dossiers: list[ManualReviewDossier], output_path: Path = DEFAULT_DOSSIERS_PATH
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    serializable = [dossier.to_dict() for dossier in dossiers]
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(serializable, f, indent=2, ensure_ascii=False)


def load_dossiers(output_path: Path = DEFAULT_DOSSIERS_PATH) -> list[ManualReviewDossier]:
    if not output_path.exists():
        return []
    with output_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return [ManualReviewDossier.from_dict(item) for item in raw]


def _safe_filename(name: str) -> str:
    return name.replace(":", "_").replace("/", "_").replace("\\", "_")


def save_analysis(analysis: DocumentAnalysis, analyses_dir: Path = DEFAULT_ANALYSES_DIR) -> Path:
    analyses_dir.mkdir(parents=True, exist_ok=True)
    name = _safe_filename(analysis.tender_ref) if analysis.tender_ref else Path(analysis.pdf_path).stem
    output_path = analyses_dir / f"{name}.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(analysis.to_dict(), f, indent=2, ensure_ascii=False)
    return output_path


def analysis_exists(tender_ref: str | None, analyses_dir: Path = DEFAULT_ANALYSES_DIR) -> bool:
    """True once a real document has already been analyzed for this tender
    (i.e. save_analysis() has run for it) - used to avoid re-nagging a
    tender via a Manual Review alert, or reprocessing uploads/, once it's
    already been handled.
    """
    if not tender_ref:
        return False
    return (analyses_dir / f"{_safe_filename(tender_ref)}.json").exists()
