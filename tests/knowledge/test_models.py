from fais_agent.knowledge.models import CompanyKnowledgeBase, EMPTY_KNOWLEDGE_BASE, KnowledgeCategory


def test_empty_knowledge_base_has_no_documents_anywhere():
    for category in [
        EMPTY_KNOWLEDGE_BASE.past_projects,
        EMPTY_KNOWLEDGE_BASE.portfolio,
        EMPTY_KNOWLEDGE_BASE.iso_certificates,
        EMPTY_KNOWLEDGE_BASE.cidb_certificates,
        EMPTY_KNOWLEDGE_BASE.financial,
        EMPTY_KNOWLEDGE_BASE.staff,
        EMPTY_KNOWLEDGE_BASE.equipment,
        EMPTY_KNOWLEDGE_BASE.clients,
    ]:
        assert category.has_documents is False


def test_knowledge_category_round_trips_through_dict():
    category = KnowledgeCategory(name="cidb_certificates", path="knowledge/certificates/CIDB", files=["a.pdf"])
    assert KnowledgeCategory.from_dict(category.to_dict()) == category


def test_company_knowledge_base_round_trips_through_dict():
    kb = EMPTY_KNOWLEDGE_BASE
    assert CompanyKnowledgeBase.from_dict(kb.to_dict()) == kb
