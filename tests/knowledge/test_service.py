from fais_agent.knowledge.service import load_knowledge_base


def test_load_knowledge_base_scans_populated_and_empty_folders(tmp_path):
    (tmp_path / "past_projects").mkdir()
    (tmp_path / "past_projects" / "project_a.pdf").write_text("x")
    (tmp_path / "past_projects" / "project_b.pdf").write_text("x")
    (tmp_path / "certificates" / "CIDB").mkdir(parents=True)
    (tmp_path / "certificates" / "CIDB" / "cidb_cert.pdf").write_text("x")
    (tmp_path / "certificates" / "CIDB" / ".gitkeep").write_text("")
    # "portfolio", "certificates/ISO", "financial", "staff", "equipment",
    # "clients" deliberately left missing/empty

    kb = load_knowledge_base(knowledge_dir=tmp_path)

    assert kb.past_projects.has_documents is True
    assert kb.past_projects.file_count == 2
    assert kb.past_projects.files == ["project_a.pdf", "project_b.pdf"]

    assert kb.cidb_certificates.has_documents is True
    assert kb.cidb_certificates.files == ["cidb_cert.pdf"]  # .gitkeep excluded

    assert kb.iso_certificates.has_documents is False
    assert kb.iso_certificates.files == []

    assert kb.portfolio.has_documents is False
    assert kb.financial.has_documents is False
    assert kb.staff.has_documents is False
    assert kb.equipment.has_documents is False
    assert kb.clients.has_documents is False


def test_load_knowledge_base_missing_directory_returns_all_empty(tmp_path):
    kb = load_knowledge_base(knowledge_dir=tmp_path / "does_not_exist")

    for category in [
        kb.past_projects, kb.portfolio, kb.iso_certificates, kb.cidb_certificates,
        kb.financial, kb.staff, kb.equipment, kb.clients,
    ]:
        assert category.has_documents is False
        assert category.file_count == 0
