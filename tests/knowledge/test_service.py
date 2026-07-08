from fais_agent.knowledge.service import load_knowledge_base


def test_load_knowledge_base_scans_populated_and_empty_folders(tmp_path):
    (tmp_path / "past_projects").mkdir()
    (tmp_path / "past_projects" / "project_a.pdf").write_text("x")
    (tmp_path / "past_projects" / "project_b.pdf").write_text("x")
    (tmp_path / "past_projects" / "README.md").write_text("info")
    (tmp_path / "certificates" / "cidb").mkdir(parents=True)
    (tmp_path / "certificates" / "cidb" / "cidb_cert.pdf").write_text("x")
    (tmp_path / "certificates" / "cidb" / ".gitkeep").write_text("")
    (tmp_path / "certificates" / "cidb" / "README.md").write_text("info")
    (tmp_path / "company_profile").mkdir()
    (tmp_path / "company_profile" / "profile.pdf").write_text("x")
    # "portfolio", "certificates/iso", "financial", "staff", "equipment",
    # "clients" deliberately left missing/empty

    kb = load_knowledge_base(knowledge_dir=tmp_path)

    assert kb.past_projects.has_documents is True
    assert kb.past_projects.file_count == 2
    assert kb.past_projects.files == ["project_a.pdf", "project_b.pdf"]  # README.md excluded

    assert kb.cidb_certificates.has_documents is True
    assert kb.cidb_certificates.files == ["cidb_cert.pdf"]  # .gitkeep, README.md excluded

    assert kb.company_profile.has_documents is True
    assert kb.company_profile.files == ["profile.pdf"]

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
        kb.past_projects, kb.portfolio, kb.company_profile, kb.iso_certificates,
        kb.cidb_certificates, kb.financial, kb.staff, kb.equipment, kb.clients,
    ]:
        assert category.has_documents is False
        assert category.file_count == 0


def test_load_knowledge_base_only_readme_present_counts_as_empty(tmp_path):
    (tmp_path / "certificates" / "iso").mkdir(parents=True)
    (tmp_path / "certificates" / "iso" / "README.md").write_text("info")

    kb = load_knowledge_base(knowledge_dir=tmp_path)

    assert kb.iso_certificates.has_documents is False
    assert kb.iso_certificates.files == []


def test_load_knowledge_base_scans_real_project_folders_without_error():
    """Smoke test against the real knowledge/ directory shipped with this
    repo - doesn't assert on file counts (a real user may have dropped
    real documents in by the time this runs), just that every category
    resolves without error and README.md never counts as a document.
    """
    kb = load_knowledge_base()

    for category in [
        kb.past_projects, kb.portfolio, kb.company_profile, kb.iso_certificates,
        kb.cidb_certificates, kb.financial, kb.staff, kb.equipment, kb.clients,
    ]:
        assert "README.md" not in category.files
