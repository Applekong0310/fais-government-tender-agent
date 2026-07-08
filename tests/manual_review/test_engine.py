from fais_agent.manual_review.engine import analyze_text, build_dossier, build_requirements_checklist
from fais_agent.profile.models import Capability, MofCode

OUR_MOF_CODES = [
    MofCode(code="221305", description="Stage / exhibition / carnival / event setup"),
    MofCode(code="221304", description="Audio visual"),
]
CAPABILITIES = [
    Capability(id="stage_setup", name="Stage setup"),
    Capability(id="audio_visual", name="Audio visual"),
]
KEYWORD_MAP = {
    "221305": ["stage setup", "exhibition setup", "carnival setup"],
    "221304": ["audio visual", "av equipment"],
}


def test_build_dossier_with_keyword_hits_predicts_relevant_code():
    dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="eperolehan:1",
        title="PEROLEHAN PERKHIDMATAN STAGE SETUP UNTUK KARNIVAL",
        agency="Jabatan Belia dan Sukan",
        detail_url=None,
        why_manual_review="ePerolehan requires manual review.",
        our_mof_codes=OUR_MOF_CODES,
        capabilities=CAPABILITIES,
        keyword_map=KEYWORD_MAP,
    )

    assert dossier.predicted_match_probability > 5
    assert dossier.predicted_mof_codes[0].code == "221305"
    assert "Stage setup" in dossier.predicted_capabilities
    assert "eperolehan.gov.my" in dossier.download_instructions
    assert dossier.why_manual_review == "ePerolehan requires manual review."


def test_build_dossier_with_no_hits_gets_floor_probability():
    dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="eperolehan:2",
        title="PEMBEKALAN UBAT-UBATAN UNTUK HOSPITAL",
        agency="Kementerian Kesihatan",
        detail_url=None,
        why_manual_review="ePerolehan requires manual review.",
        our_mof_codes=OUR_MOF_CODES,
        capabilities=CAPABILITIES,
        keyword_map=KEYWORD_MAP,
    )

    assert dossier.predicted_match_probability == 5
    assert dossier.predicted_mof_codes == []
    assert dossier.predicted_capabilities == []


def test_build_dossier_probability_never_reaches_certainty():
    dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="eperolehan:3",
        title="STAGE SETUP EXHIBITION SETUP CARNIVAL SETUP AUDIO VISUAL AV EQUIPMENT",
        agency="Sample Agency",
        detail_url=None,
        why_manual_review="x",
        our_mof_codes=OUR_MOF_CODES,
        capabilities=CAPABILITIES,
        keyword_map=KEYWORD_MAP,
    )
    assert dossier.predicted_match_probability <= 80


def test_download_instructions_differ_by_source():
    eperolehan_dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="e:1",
        title="T",
        agency="A",
        detail_url=None,
        why_manual_review="x",
        our_mof_codes=[],
        capabilities=[],
        keyword_map={},
    )
    myprocurement_dossier = build_dossier(
        source_id="myprocurement",
        tender_ref="m:1",
        title="T",
        agency="A",
        detail_url="https://myprocurement.treasury.gov.my/advertisements/tender/xyz",
        why_manual_review="x",
        our_mof_codes=[],
        capabilities=[],
        keyword_map={},
    )
    assert "eperolehan.gov.my" in eperolehan_dossier.download_instructions
    assert (
        "myprocurement.treasury.gov.my/advertisements/tender/xyz"
        in myprocurement_dossier.download_instructions
    )


def test_analyze_text_finds_exact_code_and_scores_near_certain():
    text = "This tender covers Kod Bidang 221305 for stage setup services."
    analysis = analyze_text(
        text,
        OUR_MOF_CODES,
        CAPABILITIES,
        KEYWORD_MAP,
        tender_ref="myprocurement:1",
        source_id="myprocurement",
        title="T",
        pdf_path="dummy.pdf",
    )
    assert analysis.extractable_text_found is True
    assert analysis.refined_match_probability == 97
    assert any(c.code == "221305" for c in analysis.found_mof_codes)
    assert "explicitly stated" in analysis.summary


def test_analyze_text_keyword_only_scores_lower_than_exact_code():
    text = "This document is about stage setup for a national event."
    analysis = analyze_text(
        text,
        OUR_MOF_CODES,
        CAPABILITIES,
        KEYWORD_MAP,
        tender_ref=None,
        source_id=None,
        title=None,
        pdf_path="dummy.pdf",
    )
    assert analysis.refined_match_probability < 97
    assert analysis.found_mof_codes[0].code == "221305"


def test_analyze_text_irrelevant_document_scores_floor():
    text = "This document is about medical supplies for a hospital."
    analysis = analyze_text(
        text,
        OUR_MOF_CODES,
        CAPABILITIES,
        KEYWORD_MAP,
        tender_ref=None,
        source_id=None,
        title=None,
        pdf_path="dummy.pdf",
    )
    assert analysis.refined_match_probability == 5
    assert analysis.found_mof_codes == []


def test_analyze_text_empty_text_flags_scanned_document():
    analysis = analyze_text(
        "",
        OUR_MOF_CODES,
        CAPABILITIES,
        KEYWORD_MAP,
        tender_ref=None,
        source_id=None,
        title=None,
        pdf_path="dummy.pdf",
    )
    assert analysis.extractable_text_found is False
    assert analysis.refined_match_probability == 0
    assert "scanned image" in analysis.summary


def test_build_requirements_checklist_detects_known_requirements():
    text = (
        "Bidder must hold a valid CIDB registration and ISO 9001 certification. "
        "A bank guarantee and company profile are required. Estimated budget RM 120,500.00."
    )
    checklist = build_requirements_checklist(text, winning_probability=72)

    assert checklist.needs_cidb is True
    assert checklist.needs_iso is True
    assert checklist.needs_bank_guarantee is True
    assert checklist.needs_company_profile is True
    assert checklist.needs_presentation is False
    assert checklist.needs_past_experience is False
    assert checklist.needs_technical_proposal is False
    assert checklist.budget == "RM 120,500.00"
    assert checklist.winning_probability == 72
    assert "CIDB registration" in checklist.summary


def test_build_requirements_checklist_no_hits_reports_nothing_detected():
    checklist = build_requirements_checklist("SEBUTHARGA MEMBEKAL ALAT TULIS", winning_probability=5)

    assert checklist.needs_cidb is False
    assert checklist.needs_iso is False
    assert checklist.needs_presentation is False
    assert checklist.needs_company_profile is False
    assert checklist.needs_bank_guarantee is False
    assert checklist.needs_past_experience is False
    assert checklist.needs_technical_proposal is False
    assert checklist.budget is None
    assert "No CIDB/ISO" in checklist.summary


def test_build_dossier_uses_supplied_winning_probability():
    dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="e:1",
        title="PEROLEHAN PERKHIDMATAN STAGE SETUP",
        agency="Jabatan Belia dan Sukan",
        detail_url=None,
        why_manual_review="x",
        our_mof_codes=OUR_MOF_CODES,
        capabilities=CAPABILITIES,
        keyword_map=KEYWORD_MAP,
        winning_probability=88,
    )
    assert dossier.checklist.winning_probability == 88
    # predicted_match_probability (title-guess confidence) stays independent
    # of winning_probability (the real Phase 6 opportunity score)
    assert dossier.predicted_match_probability != 88


def test_build_dossier_without_winning_probability_falls_back_to_title_guess():
    dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="e:2",
        title="PEROLEHAN PERKHIDMATAN STAGE SETUP",
        agency="Jabatan Belia dan Sukan",
        detail_url=None,
        why_manual_review="x",
        our_mof_codes=OUR_MOF_CODES,
        capabilities=CAPABILITIES,
        keyword_map=KEYWORD_MAP,
    )
    assert dossier.checklist.winning_probability == dossier.predicted_match_probability


def test_analyze_text_uses_supplied_winning_probability():
    text = "This tender covers Kod Bidang 221305 for stage setup services."
    analysis = analyze_text(
        text,
        OUR_MOF_CODES,
        CAPABILITIES,
        KEYWORD_MAP,
        tender_ref="myprocurement:1",
        source_id="myprocurement",
        title="T",
        pdf_path="dummy.pdf",
        winning_probability=63,
    )
    assert analysis.checklist.winning_probability == 63
    assert analysis.refined_match_probability == 97  # unaffected - a separate metric
