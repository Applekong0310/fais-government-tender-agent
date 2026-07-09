from fais_agent.knowledge.models import EMPTY_KNOWLEDGE_BASE, CompanyKnowledgeBase, KnowledgeCategory
from fais_agent.manual_review.engine import (
    analyze_text,
    assess_readiness,
    build_dossier,
    build_requirements_checklist,
)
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


def test_build_dossier_carries_closing_date_and_recommended_action_when_supplied():
    dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="e:1",
        title="T",
        agency="A",
        detail_url=None,
        why_manual_review="x",
        our_mof_codes=[],
        capabilities=[],
        keyword_map={},
        closing_date="20/07/2026",
        recommended_action="Worth reviewing - assess fit before committing.",
    )

    assert dossier.closing_date == "20/07/2026"
    assert dossier.recommended_action == "Worth reviewing - assess fit before committing."


def test_build_dossier_defaults_closing_date_and_recommended_action_to_none():
    dossier = build_dossier(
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

    assert dossier.closing_date is None
    assert dossier.recommended_action is None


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


def _knowledge_base(**overrides):
    categories = {
        "past_projects": KnowledgeCategory(name="past_projects", path="", files=[]),
        "portfolio": KnowledgeCategory(name="portfolio", path="", files=[]),
        "company_profile": KnowledgeCategory(name="company_profile", path="", files=[]),
        "iso_certificates": KnowledgeCategory(name="iso_certificates", path="", files=[]),
        "cidb_certificates": KnowledgeCategory(name="cidb_certificates", path="", files=[]),
        "financial": KnowledgeCategory(name="financial", path="", files=[]),
        "staff": KnowledgeCategory(name="staff", path="", files=[]),
        "equipment": KnowledgeCategory(name="equipment", path="", files=[]),
        "clients": KnowledgeCategory(name="clients", path="", files=[]),
    }
    categories.update(overrides)
    return CompanyKnowledgeBase(**categories)


def test_assess_readiness_ready_when_nothing_needed():
    checklist = build_requirements_checklist("SEBUTHARGA MEMBEKAL ALAT TULIS", winning_probability=10)
    readiness = assess_readiness(checklist, EMPTY_KNOWLEDGE_BASE)

    assert readiness.overall_ready is True
    assert readiness.gaps == []
    assert readiness.cidb_ready is True  # trivially true - not needed
    assert readiness.readiness_percentage == 100  # nothing needed = nothing to be short on


def test_assess_readiness_flags_gap_when_needed_but_no_evidence():
    checklist = build_requirements_checklist(
        "Bidder must hold a valid CIDB registration.", winning_probability=50
    )
    readiness = assess_readiness(checklist, EMPTY_KNOWLEDGE_BASE)

    assert checklist.needs_cidb is True
    assert readiness.cidb_ready is False
    assert readiness.overall_ready is False
    assert any("CIDB" in gap for gap in readiness.gaps)
    assert readiness.readiness_percentage == 0  # only thing needed, and it's missing


def test_assess_readiness_ready_when_evidence_present():
    checklist = build_requirements_checklist(
        "Bidder must hold a valid CIDB registration.", winning_probability=50
    )
    kb = _knowledge_base(
        cidb_certificates=KnowledgeCategory(
            name="cidb_certificates", path="knowledge/certificates/cidb", files=["cidb_cert.pdf"]
        )
    )
    readiness = assess_readiness(checklist, kb)

    assert readiness.cidb_ready is True
    assert readiness.cidb_evidence == ["cidb_cert.pdf"]
    assert readiness.overall_ready is True
    assert readiness.gaps == []
    assert readiness.readiness_percentage == 100


def test_assess_readiness_percentage_reflects_partial_readiness():
    checklist = build_requirements_checklist(
        "Bidder must hold a valid CIDB registration and ISO 9001 certification "
        "and submit a company profile.",
        winning_probability=50,
    )
    assert checklist.needs_cidb is True
    assert checklist.needs_iso is True
    assert checklist.needs_company_profile is True

    kb = _knowledge_base(
        cidb_certificates=KnowledgeCategory(
            name="cidb_certificates", path="knowledge/certificates/cidb", files=["cidb_cert.pdf"]
        )
    )  # ISO and company profile still missing
    readiness = assess_readiness(checklist, kb)

    assert readiness.cidb_ready is True
    assert readiness.iso_ready is False
    assert readiness.company_profile_ready is False
    assert readiness.readiness_percentage == 33  # 1 of 3 needed items ready
    assert readiness.overall_ready is False
    assert len(readiness.gaps) == 2


def test_assess_readiness_presentation_and_technical_proposal_are_reminders_not_gaps():
    checklist = build_requirements_checklist(
        "A presentation and technical proposal are required.", winning_probability=50
    )
    readiness = assess_readiness(checklist, EMPTY_KNOWLEDGE_BASE)

    assert checklist.needs_presentation is True
    assert checklist.needs_technical_proposal is True
    assert readiness.gaps == []  # no knowledge/ category for these - not a document gap
    assert readiness.overall_ready is True  # reminders don't block readiness
    assert readiness.readiness_percentage == 100  # neither is a tracked/document-backed item
    assert len(readiness.reminders) == 2


def test_assess_readiness_company_profile_checks_company_profile_folder_not_portfolio():
    checklist = build_requirements_checklist(
        "A company profile must be submitted.", winning_probability=50
    )
    kb_with_portfolio_only = _knowledge_base(
        portfolio=KnowledgeCategory(name="portfolio", path="knowledge/portfolio", files=["brochure.pdf"])
    )
    readiness = assess_readiness(checklist, kb_with_portfolio_only)

    # portfolio/ having files does NOT satisfy "needs company profile" -
    # only knowledge/company_profile/ does
    assert readiness.company_profile_ready is False

    kb_with_company_profile = _knowledge_base(
        company_profile=KnowledgeCategory(
            name="company_profile", path="knowledge/company_profile", files=["profile.pdf"]
        )
    )
    readiness = assess_readiness(checklist, kb_with_company_profile)
    assert readiness.company_profile_ready is True


def test_build_dossier_uses_supplied_knowledge_base():
    kb = _knowledge_base(
        cidb_certificates=KnowledgeCategory(
            name="cidb_certificates", path="knowledge/certificates/CIDB", files=["cidb_cert.pdf"]
        )
    )
    dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="e:1",
        title="TENDER REQUIRES CIDB REGISTRATION",
        agency="Agency",
        detail_url=None,
        why_manual_review="x",
        our_mof_codes=[],
        capabilities=[],
        keyword_map={},
        knowledge_base=kb,
    )
    assert dossier.readiness.cidb_ready is True
    assert dossier.readiness.cidb_evidence == ["cidb_cert.pdf"]


def test_build_dossier_without_knowledge_base_defaults_to_empty():
    dossier = build_dossier(
        source_id="eperolehan",
        tender_ref="e:1",
        title="TENDER REQUIRES CIDB REGISTRATION",
        agency="Agency",
        detail_url=None,
        why_manual_review="x",
        our_mof_codes=[],
        capabilities=[],
        keyword_map={},
    )
    assert dossier.readiness.cidb_ready is False
    assert dossier.readiness.overall_ready is False
