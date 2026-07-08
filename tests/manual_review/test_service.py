from fais_agent.manual_review import service, storage
from fais_agent.manual_review.models import (
    ManualReviewDossier,
    RequirementsChecklist,
    TenderReadiness,
)
from fais_agent.monitor.models import TenderListing
from fais_agent.monitor.sources import TenderSource
from fais_agent.profile.models import Capability, MofCode


def _checklist(**overrides):
    defaults = dict(
        budget=None,
        needs_cidb=False,
        needs_iso=False,
        needs_presentation=False,
        needs_company_profile=False,
        needs_bank_guarantee=False,
        needs_past_experience=False,
        needs_technical_proposal=False,
        winning_probability=40,
        summary="No requirements detected yet.",
    )
    defaults.update(overrides)
    return RequirementsChecklist(**defaults)


def _readiness(**overrides):
    defaults = dict(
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
    defaults.update(overrides)
    return TenderReadiness(**defaults)


def _listing(ref, title, mof_code=None):
    return TenderListing(
        source_id="src", tender_ref=ref, title=title, agency="Sample Agency", mof_code=mof_code
    )


def test_generate_manual_review_dossiers_covers_weak_and_zero_matches(tmp_path, monkeypatch):
    # eperolehan ALWAYS needs manual review (per Phase 4), regardless of
    # whether the tender text matched any of our keywords at all - this is
    # the key difference from Phase 7's report, which only shows matched
    # (score > 0) tenders.
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])

    listings = [
        _listing("a", "TENDER FOR STAGE SETUP SERVICES"),  # keyword hit
        _listing("b", "IRRELEVANT MEDICAL SUPPLIES TENDER"),  # zero hits
    ]
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: listings)
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_capabilities", lambda: [Capability(id="stage_setup", name="Stage setup")])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {"221305": ["stage setup"]})

    output_path = tmp_path / "dossiers.json"
    dossiers = service.generate_manual_review_dossiers(
        output_path=output_path,
        raw_data_dir=tmp_path / "raw",
        download_metadata_dir=tmp_path / "downloads",
    )

    assert len(dossiers) == 2  # BOTH included, unlike the Phase 7 report
    assert dossiers[0].tender_ref == "a"  # sorted best-probability first
    assert dossiers[0].predicted_match_probability > dossiers[1].predicted_match_probability

    # Winning Probability reuses Phase 6's real opportunity_score (keyword
    # match + capability fit, etc.), not the title-guess predicted_match_probability
    assert dossiers[0].checklist.winning_probability > dossiers[1].checklist.winning_probability

    saved = storage.load_dossiers(output_path)
    assert saved == dossiers

    # neither title mentions CIDB/ISO/etc, so nothing is "needed" - readiness
    # is trivially satisfied even with an empty (real, default) knowledge base
    assert dossiers[0].readiness.overall_ready is True


def test_generate_manual_review_dossiers_flags_gap_when_evidence_missing(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: [_listing("a", "TENDER REQUIRES CIDB REGISTRATION")])
    monkeypatch.setattr(service, "load_mof_codes", lambda: [])
    monkeypatch.setattr(service, "load_capabilities", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    knowledge_dir = tmp_path / "knowledge"
    (knowledge_dir / "certificates" / "CIDB").mkdir(parents=True)
    # no file placed inside -> CIDB certificate is required but missing

    dossiers = service.generate_manual_review_dossiers(
        output_path=tmp_path / "dossiers.json",
        raw_data_dir=tmp_path / "raw",
        download_metadata_dir=tmp_path / "downloads",
        knowledge_dir=knowledge_dir,
    )

    assert dossiers[0].checklist.needs_cidb is True
    assert dossiers[0].readiness.cidb_ready is False
    assert dossiers[0].readiness.overall_ready is False
    assert "CIDB certificate" in dossiers[0].readiness.gaps[0]


def test_generate_manual_review_dossiers_ready_when_evidence_present(tmp_path, monkeypatch):
    source = TenderSource(
        id="src", name="Src", url="https://example.com", parser="eperolehan_notice_board"
    )
    monkeypatch.setattr(service, "load_tender_sources", lambda *a, **k: [source])
    monkeypatch.setattr(service, "fetch_all_current_listings", lambda: [_listing("a", "TENDER REQUIRES CIDB REGISTRATION")])
    monkeypatch.setattr(service, "load_mof_codes", lambda: [])
    monkeypatch.setattr(service, "load_capabilities", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    knowledge_dir = tmp_path / "knowledge"
    (knowledge_dir / "certificates" / "CIDB").mkdir(parents=True)
    (knowledge_dir / "certificates" / "CIDB" / "cidb_cert.pdf").write_text("x")

    dossiers = service.generate_manual_review_dossiers(
        output_path=tmp_path / "dossiers.json",
        raw_data_dir=tmp_path / "raw",
        download_metadata_dir=tmp_path / "downloads",
        knowledge_dir=knowledge_dir,
    )

    assert dossiers[0].readiness.cidb_ready is True
    assert dossiers[0].readiness.cidb_evidence == ["cidb_cert.pdf"]
    assert dossiers[0].readiness.overall_ready is True
    assert dossiers[0].readiness.gaps == []


def test_analyze_uploaded_pdf_attaches_dossier_context(tmp_path, monkeypatch):
    dossiers_path = tmp_path / "dossiers.json"
    storage.save_dossiers(
        [
            ManualReviewDossier(
                source_id="eperolehan",
                tender_ref="eperolehan:abc",
                title="TENDER FOR STAGE SETUP SERVICES",
                agency="Sample Agency",
                detail_url=None,
                why_manual_review="Manual review required.",
                predicted_match_probability=40,
                predicted_mof_codes=[],
                predicted_capabilities=[],
                download_instructions="Go to the notice board.",
                checklist=_checklist(winning_probability=72),
                readiness=_readiness(),
            )
        ],
        dossiers_path,
    )

    monkeypatch.setattr(service, "extract_text", lambda path: "Kod Bidang 221305 stage setup")
    monkeypatch.setattr(
        service, "load_mof_codes", lambda: [MofCode(code="221305", description="Stage setup")]
    )
    monkeypatch.setattr(service, "load_capabilities", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {"221305": ["stage setup"]})

    analyses_dir = tmp_path / "analyses"
    analysis = service.analyze_uploaded_pdf(
        tmp_path / "fake.pdf",
        tender_ref="eperolehan:abc",
        dossiers_path=dossiers_path,
        analyses_dir=analyses_dir,
    )

    assert analysis.title == "TENDER FOR STAGE SETUP SERVICES"
    assert analysis.source_id == "eperolehan"
    assert analysis.refined_match_probability == 97
    # winning_probability is carried over from the dossier's real
    # opportunity_score, not recomputed from refined_match_probability
    assert analysis.checklist.winning_probability == 72
    assert (analyses_dir / "eperolehan_abc.json").exists()


def test_analyze_uploaded_pdf_without_matching_dossier_still_works(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "extract_text", lambda path: "unrelated medical supplies")
    monkeypatch.setattr(service, "load_mof_codes", lambda: [])
    monkeypatch.setattr(service, "load_capabilities", lambda: [])
    monkeypatch.setattr(service, "load_tender_keywords", lambda: {})

    analysis = service.analyze_uploaded_pdf(
        tmp_path / "fake.pdf",
        tender_ref=None,
        dossiers_path=tmp_path / "no_dossiers.json",
        analyses_dir=tmp_path / "analyses",
    )

    assert analysis.title is None
    assert analysis.refined_match_probability == 5
    # no dossier context to inherit from - falls back to refined_match_probability
    assert analysis.checklist.winning_probability == 5
