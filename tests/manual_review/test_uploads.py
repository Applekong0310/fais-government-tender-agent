from fais_agent.manual_review import storage, uploads
from fais_agent.manual_review.models import (
    ManualReviewDossier,
    RequirementsChecklist,
    TenderReadiness,
)
from fais_agent.profile.models import MofCode


def _checklist(winning_probability=40):
    return RequirementsChecklist(
        budget=None,
        needs_cidb=False,
        needs_iso=False,
        needs_presentation=False,
        needs_company_profile=False,
        needs_bank_guarantee=False,
        needs_past_experience=False,
        needs_technical_proposal=False,
        winning_probability=winning_probability,
        summary="No requirements detected yet.",
    )


def _readiness():
    return TenderReadiness(
        cidb_ready=True,
        cidb_evidence=[],
        iso_ready=True,
        iso_evidence=[],
        bank_guarantee_ready=True,
        financial_evidence=[],
        past_experience_ready=True,
        past_experience_evidence=[],
        company_profile_ready=True,
        company_profile_evidence=[],
        overall_ready=True,
        readiness_percentage=100,
        gaps=[],
        reminders=[],
    )


def _dossier(tender_ref, agency, title="Sample tender", winning_probability=40):
    return ManualReviewDossier(
        source_id="eperolehan",
        tender_ref=tender_ref,
        title=title,
        agency=agency,
        detail_url=None,
        why_manual_review="Manual review required.",
        predicted_match_probability=40,
        predicted_mof_codes=[],
        predicted_capabilities=[],
        download_instructions="Go to the notice board.",
        checklist=_checklist(winning_probability),
        readiness=_readiness(),
    )


def test_sanitize_agency_folder_name_strips_unsafe_characters():
    assert uploads.sanitize_agency_folder_name("Tourism Malaysia") == "Tourism Malaysia"
    assert (
        uploads.sanitize_agency_folder_name('JKN Pulau Pinang / Hospital: Test?')
        == "JKN Pulau Pinang Hospital Test"
    )
    assert uploads.sanitize_agency_folder_name("  Extra   Spaces  ") == "Extra Spaces"


def test_returns_empty_list_when_uploads_dir_missing(tmp_path):
    results = uploads.process_uploads_folder(
        uploads_dir=tmp_path / "does_not_exist",
        dossiers_path=tmp_path / "dossiers.json",
        analyses_dir=tmp_path / "analyses",
    )
    assert results == []


def test_skips_folder_with_no_pdf_files(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "load_mof_codes", lambda: [])
    monkeypatch.setattr(uploads, "load_capabilities", lambda: [])
    monkeypatch.setattr(uploads, "load_tender_keywords", lambda: {})

    dossiers_path = tmp_path / "dossiers.json"
    storage.save_dossiers([_dossier("eperolehan:1", "Tourism Malaysia")], dossiers_path)

    uploads_dir = tmp_path / "uploads"
    agency_folder = uploads_dir / "Tourism Malaysia"
    agency_folder.mkdir(parents=True)
    (agency_folder / "notes.txt").write_text("not a pdf")

    results = uploads.process_uploads_folder(
        uploads_dir=uploads_dir,
        dossiers_path=dossiers_path,
        analyses_dir=tmp_path / "analyses",
        knowledge_dir=tmp_path / "knowledge",
    )

    assert results == []
    assert (agency_folder / "notes.txt").exists()  # left in place, untouched


def test_processes_single_matching_dossier_and_moves_files(tmp_path, monkeypatch):
    monkeypatch.setattr(
        uploads, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(uploads, "load_capabilities", lambda: [])
    monkeypatch.setattr(uploads, "load_tender_keywords", lambda: {"221305": ["stage setup"]})
    monkeypatch.setattr(uploads, "extract_text", lambda path: f"text from {path.name}: Kod Bidang 221305")

    dossiers_path = tmp_path / "dossiers.json"
    storage.save_dossiers(
        [_dossier("eperolehan:1", "Tourism Malaysia", title="International Roadshow 2026", winning_probability=93)],
        dossiers_path,
    )

    uploads_dir = tmp_path / "uploads"
    agency_folder = uploads_dir / "Tourism Malaysia"
    agency_folder.mkdir(parents=True)
    (agency_folder / "rfq.pdf").write_bytes(b"fake pdf 1")
    (agency_folder / "bq.pdf").write_bytes(b"fake pdf 2")

    analyses_dir = tmp_path / "analyses"
    results = uploads.process_uploads_folder(
        uploads_dir=uploads_dir,
        dossiers_path=dossiers_path,
        analyses_dir=analyses_dir,
        knowledge_dir=tmp_path / "knowledge",
    )

    assert len(results) == 1
    result = results[0]
    assert result.status == uploads.STATUS_PROCESSED
    assert result.tender_ref == "eperolehan:1"
    assert result.analysis is not None
    assert result.analysis.refined_match_probability == 97  # our own MOF code found in text
    assert result.analysis.checklist.winning_probability == 93  # carried from dossier

    # files moved into _processed/, not left (or deleted) in the agency folder
    assert not (agency_folder / "rfq.pdf").exists()
    assert not (agency_folder / "bq.pdf").exists()
    processed_dir = agency_folder / "_processed"
    assert (processed_dir / "rfq.pdf").exists()
    assert (processed_dir / "bq.pdf").exists()

    # analysis persisted the same way analyze_uploaded_pdf() would
    assert (analyses_dir / "eperolehan_1.json").exists()


def test_skips_with_no_match_when_agency_has_no_open_dossier(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "load_mof_codes", lambda: [])
    monkeypatch.setattr(uploads, "load_capabilities", lambda: [])
    monkeypatch.setattr(uploads, "load_tender_keywords", lambda: {})

    dossiers_path = tmp_path / "dossiers.json"
    storage.save_dossiers([_dossier("eperolehan:1", "Some Other Agency")], dossiers_path)

    uploads_dir = tmp_path / "uploads"
    agency_folder = uploads_dir / "Tourism Malaysia"
    agency_folder.mkdir(parents=True)
    (agency_folder / "rfq.pdf").write_bytes(b"fake pdf")

    results = uploads.process_uploads_folder(
        uploads_dir=uploads_dir,
        dossiers_path=dossiers_path,
        analyses_dir=tmp_path / "analyses",
        knowledge_dir=tmp_path / "knowledge",
    )

    assert len(results) == 1
    assert results[0].status == uploads.STATUS_SKIPPED_NO_MATCH
    assert (agency_folder / "rfq.pdf").exists()  # left in place, not guessed at


def test_skips_ambiguous_when_agency_has_multiple_open_dossiers(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "load_mof_codes", lambda: [])
    monkeypatch.setattr(uploads, "load_capabilities", lambda: [])
    monkeypatch.setattr(uploads, "load_tender_keywords", lambda: {})

    dossiers_path = tmp_path / "dossiers.json"
    storage.save_dossiers(
        [
            _dossier("eperolehan:1", "Tourism Malaysia", title="Tender A"),
            _dossier("eperolehan:2", "Tourism Malaysia", title="Tender B"),
        ],
        dossiers_path,
    )

    uploads_dir = tmp_path / "uploads"
    agency_folder = uploads_dir / "Tourism Malaysia"
    agency_folder.mkdir(parents=True)
    (agency_folder / "rfq.pdf").write_bytes(b"fake pdf")

    results = uploads.process_uploads_folder(
        uploads_dir=uploads_dir,
        dossiers_path=dossiers_path,
        analyses_dir=tmp_path / "analyses",
        knowledge_dir=tmp_path / "knowledge",
    )

    assert len(results) == 1
    assert results[0].status == uploads.STATUS_SKIPPED_AMBIGUOUS
    assert "eperolehan:1" in results[0].detail
    assert "eperolehan:2" in results[0].detail
    assert (agency_folder / "rfq.pdf").exists()  # left in place, not guessed at


def test_combines_text_from_multiple_files_in_one_analysis(tmp_path, monkeypatch):
    seen_paths = []

    def fake_extract(path):
        seen_paths.append(path.name)
        if path.name == "rfq.pdf":
            return "This tender needs CIDB registration."
        return "This tender needs ISO 9001 certification."

    monkeypatch.setattr(uploads, "load_mof_codes", lambda: [])
    monkeypatch.setattr(uploads, "load_capabilities", lambda: [])
    monkeypatch.setattr(uploads, "load_tender_keywords", lambda: {})
    monkeypatch.setattr(uploads, "extract_text", fake_extract)

    dossiers_path = tmp_path / "dossiers.json"
    storage.save_dossiers([_dossier("eperolehan:1", "Tourism Malaysia")], dossiers_path)

    uploads_dir = tmp_path / "uploads"
    agency_folder = uploads_dir / "Tourism Malaysia"
    agency_folder.mkdir(parents=True)
    (agency_folder / "rfq.pdf").write_bytes(b"1")
    (agency_folder / "spec.pdf").write_bytes(b"2")

    results = uploads.process_uploads_folder(
        uploads_dir=uploads_dir,
        dossiers_path=dossiers_path,
        analyses_dir=tmp_path / "analyses",
        knowledge_dir=tmp_path / "knowledge",
    )

    assert sorted(seen_paths) == ["rfq.pdf", "spec.pdf"]
    analysis = results[0].analysis
    assert analysis.checklist.needs_cidb is True
    assert analysis.checklist.needs_iso is True


def test_does_not_recurse_into_processed_subfolder(tmp_path, monkeypatch):
    monkeypatch.setattr(uploads, "load_mof_codes", lambda: [])
    monkeypatch.setattr(uploads, "load_capabilities", lambda: [])
    monkeypatch.setattr(uploads, "load_tender_keywords", lambda: {})

    uploads_dir = tmp_path / "uploads"
    processed_lookalike = uploads_dir / uploads.PROCESSED_SUBFOLDER_NAME
    processed_lookalike.mkdir(parents=True)
    (processed_lookalike / "old.pdf").write_bytes(b"x")

    results = uploads.process_uploads_folder(
        uploads_dir=uploads_dir,
        dossiers_path=tmp_path / "dossiers.json",
        analyses_dir=tmp_path / "analyses",
        knowledge_dir=tmp_path / "knowledge",
    )

    assert results == []
