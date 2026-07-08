"""Scans knowledge/ to build a CompanyKnowledgeBase snapshot - the only
place in this package that touches disk.
"""

from pathlib import Path

from .models import CompanyKnowledgeBase, KnowledgeCategory

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"

# Maps each CompanyKnowledgeBase field to its subfolder under knowledge/.
CATEGORY_SUBPATHS = {
    "past_projects": ("past_projects",),
    "portfolio": ("portfolio",),
    "company_profile": ("company_profile",),
    "iso_certificates": ("certificates", "iso"),
    "cidb_certificates": ("certificates", "cidb"),
    "financial": ("financial",),
    "staff": ("staff",),
    "equipment": ("equipment",),
    "clients": ("clients",),
}

# Placeholder files that mark a folder's existence in git but aren't real
# supporting documents - never counted as evidence.
_NON_DOCUMENT_FILES = {".gitkeep", "README.md"}


def _scan_category(name: str, path: Path) -> KnowledgeCategory:
    if not path.exists():
        return KnowledgeCategory(name=name, path=str(path), files=[])

    files = sorted(
        p.name for p in path.iterdir() if p.is_file() and p.name not in _NON_DOCUMENT_FILES
    )
    return KnowledgeCategory(name=name, path=str(path), files=files)


def load_knowledge_base(knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR) -> CompanyKnowledgeBase:
    """Scans every knowledge/ subfolder and reports what's actually there.
    Missing folders are treated as empty, not an error - a fresh checkout
    (or a category the user hasn't populated yet) should degrade gracefully
    to "nothing on file", not crash.
    """
    categories = {
        field_name: _scan_category(field_name, knowledge_dir.joinpath(*subpath))
        for field_name, subpath in CATEGORY_SUBPATHS.items()
    }
    return CompanyKnowledgeBase(**categories)
