from fais_agent.manual_review.engine import analyze_text, build_dossier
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
