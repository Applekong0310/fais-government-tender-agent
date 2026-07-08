"""Company knowledge base: what supporting documents (CIDB/ISO certificates,
financial statements, past project records, staff CVs, equipment lists,
client references) FAIS actually has on hand under knowledge/, used to turn
the Manual Review AI's "does this tender need X?" into "are we ready for X?".
"""

from .models import CompanyKnowledgeBase, EMPTY_KNOWLEDGE_BASE, KnowledgeCategory
from .service import DEFAULT_KNOWLEDGE_DIR, load_knowledge_base

__all__ = [
    "CompanyKnowledgeBase",
    "KnowledgeCategory",
    "EMPTY_KNOWLEDGE_BASE",
    "load_knowledge_base",
    "DEFAULT_KNOWLEDGE_DIR",
]
