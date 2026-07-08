from fais_agent.manual_review import storage
from fais_agent.manual_review.models import (
    DocumentAnalysis,
    ManualReviewDossier,
    PredictedMofCode,
    RequirementsChecklist,
    TenderReadiness,
)


def _checklist():
    return RequirementsChecklist(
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


def _dossier(tender_ref="eperolehan:1"):
    return ManualReviewDossier(
        source_id="eperolehan",
        tender_ref=tender_ref,
        title="Sample tender",
        agency="Sample Agency",
        detail_url=None,
        why_manual_review="Manual review required.",
        predicted_match_probability=40,
        predicted_mof_codes=[PredictedMofCode(code="221305", description="Stage setup", keyword_hits=["stage setup"])],
        predicted_capabilities=["Stage setup"],
        download_instructions="Go to the notice board.",
        checklist=_checklist(),
        readiness=_readiness(),
    )


def _analysis(tender_ref="myprocurement:1"):
    return DocumentAnalysis(
        tender_ref=tender_ref,
        source_id="myprocurement",
        title="Sample tender",
        pdf_path="C:/tmp/sample.pdf",
        extractable_text_found=True,
        text_length=123,
        found_mof_codes=[PredictedMofCode(code="221305", description="Stage setup", keyword_hits=["221305"])],
        found_capabilities=["Stage setup"],
        refined_match_probability=97,
        summary="Found our own registered MOF code(s)...",
        checklist=_checklist(),
        readiness=_readiness(),
    )


def test_dossiers_round_trip(tmp_path):
    output_path = tmp_path / "dossiers.json"
    dossiers = [_dossier("a"), _dossier("b")]

    storage.save_dossiers(dossiers, output_path)
    loaded = storage.load_dossiers(output_path)

    assert loaded == dossiers


def test_load_dossiers_returns_empty_list_when_no_file(tmp_path):
    assert storage.load_dossiers(tmp_path / "missing.json") == []


def test_save_analysis_writes_file_named_after_tender_ref(tmp_path):
    analysis = _analysis("myprocurement:QT123")
    output_path = storage.save_analysis(analysis, tmp_path)

    assert output_path == tmp_path / "myprocurement_QT123.json"
    assert output_path.exists()


def test_save_analysis_without_tender_ref_uses_pdf_filename(tmp_path):
    analysis = _analysis(tender_ref=None)
    output_path = storage.save_analysis(analysis, tmp_path)

    assert output_path == tmp_path / "sample.json"
