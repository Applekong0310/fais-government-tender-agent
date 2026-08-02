from fais_agent.matcher.config import (
    load_event_taxonomy,
    load_negative_keywords,
    load_procurement_intent_patterns,
)
from fais_agent.matcher.relevance import (
    PROCUREMENT_INTENT_NO_SIGNAL_SCORE,
    PROCUREMENT_INTENT_PHRASE_SCORE,
    PROCUREMENT_INTENT_VERB_ONLY_SCORE,
    STRONG_EVENT_THRESHOLD,
    TIER_A,
    TIER_B,
    TIER_C,
    TIER_D,
    _contains_keyword,
    assess_procurement_intent,
    assess_relevance,
)

# These tests exercise the real config/negative_keywords.yaml,
# config/event_taxonomy.yaml, and config/procurement_intent_patterns.yaml
# (the same files the production pipeline loads) rather than a synthetic
# fixture, so a config edit that changes real behaviour shows up here.
NEGATIVE_KEYWORDS = load_negative_keywords()
EVENT_TAXONOMY = load_event_taxonomy()
PROCUREMENT_PATTERNS = load_procurement_intent_patterns()


def _assess(title, agency, has_exact_mof_match):
    return assess_relevance(
        title,
        agency,
        has_exact_mof_match=has_exact_mof_match,
        negative_keywords=NEGATIVE_KEYWORDS,
        event_taxonomy=EVENT_TAXONOMY,
    )


def test_uniform_tender_is_excluded():
    relevance = _assess(
        "PEROLEHAN SEBUT HARGA PERKHIDMATAN MEMBEKAL PAKAIAN SIAP JAHIT TERMASUK "
        "AKSESORI SERAGAM LAPANGAN (PGA) BAGI MODUL PENGURUSAN KETENTERAMAN AWAM (POLIS)",
        "INSTITUT TADBIRAN AWAM NEGARA",
        has_exact_mof_match=False,
    )

    assert relevance.tier == TIER_D
    assert relevance.qualifies_for_manual_review is False
    assert "pakaian" in relevance.detected_negative_keywords
    assert "jahit" in relevance.detected_negative_keywords
    # regression: "tent" must NOT match inside "ketenteraman" (word-boundary fix)
    assert "tent" not in relevance.matched_positive_keywords


def test_cleaning_tender_is_excluded():
    relevance = _assess(
        "Perkhidmatan Pembersihan Bahagian Dalam dan Luar Bangunan, Memotong Rumput, "
        "Mencuci Parit, Longkang, Mengutip dan Membuang Sampah",
        "Ibu Pejabat Polis Daerah Bagan Datuk",
        has_exact_mof_match=False,
    )

    assert relevance.tier == TIER_D
    assert relevance.qualifies_for_manual_review is False
    for kw in ["pembersihan", "mencuci", "rumput", "sampah", "longkang"]:
        assert kw in relevance.detected_negative_keywords


def test_event_roadshow_exhibition_tender_is_included():
    relevance = _assess(
        "Perkhidmatan Pengurusan Acara Roadshow dan Pameran Tahun 2026",
        "Ministry of Tourism",
        has_exact_mof_match=False,
    )

    assert relevance.tier == TIER_B
    assert relevance.qualifies_for_manual_review is True
    assert relevance.event_score >= STRONG_EVENT_THRESHOLD
    assert relevance.detected_negative_keywords == []
    assert "pengurusan acara" in relevance.matched_positive_keywords
    assert "roadshow" in relevance.matched_positive_keywords
    assert "pameran" in relevance.matched_positive_keywords


def test_pa_system_tender_is_included():
    relevance = _assess(
        "Bekalan PA System dan Sistem Bunyi untuk Majlis Rasmi Kerajaan",
        "Jabatan Perdana Menteri",
        has_exact_mof_match=False,
    )

    assert relevance.tier == TIER_B
    assert relevance.qualifies_for_manual_review is True
    assert "pa system" in relevance.matched_positive_keywords


def test_souvenir_alone_is_not_included():
    """A bare souvenir/cenderamata tender with no other event or corporate
    context is only Tier C (weak signal) - a single generic keyword must
    never be enough to recommend a tender on its own.
    """
    relevance = _assess("Membekal Cenderamata", "Agency X", has_exact_mof_match=False)

    assert relevance.tier == TIER_C
    assert relevance.qualifies_for_manual_review is False
    assert relevance.event_score < STRONG_EVENT_THRESHOLD
    assert "cenderamata" in relevance.matched_positive_keywords


def test_souvenir_with_event_or_corporate_context_is_included():
    relevance = _assess(
        "Membekal Cenderamata untuk Majlis Korporat Syarikat", "Agency X", has_exact_mof_match=False
    )

    assert relevance.tier == TIER_B
    assert relevance.qualifies_for_manual_review is True
    assert "cenderamata" in relevance.matched_positive_keywords
    assert "majlis" in relevance.matched_positive_keywords


def test_exact_mof_match_is_always_tier_a_and_included():
    relevance = _assess(
        "Some completely generic title with no keywords at all", "Some Agency", has_exact_mof_match=True
    )

    assert relevance.tier == TIER_A
    assert relevance.qualifies_for_manual_review is True


def test_exact_mof_match_overrides_negative_keyword_but_notes_it():
    """Tier A is authoritative (the government portal told us the tender's
    official category) - a negative keyword must not exclude it, but
    should still be recorded/mentioned for transparency.
    """
    relevance = _assess(
        "Perkhidmatan Pembersihan dan Penyelenggaraan", "Agency X", has_exact_mof_match=True
    )

    assert relevance.tier == TIER_A
    assert relevance.qualifies_for_manual_review is True
    assert "pembersihan" in relevance.detected_negative_keywords
    assert "overridden" in relevance.reason.lower()


def test_no_signal_at_all_is_tier_d():
    relevance = _assess("Tender Membekal Alat Ganti Kenderaan", "Agency X", has_exact_mof_match=False)

    assert relevance.tier == TIER_D
    assert relevance.qualifies_for_manual_review is False
    assert relevance.event_score == 0
    assert relevance.matched_positive_keywords == []
    assert relevance.detected_negative_keywords == []


def test_single_weak_keyword_is_tier_c_not_tier_b():
    """A tender should NOT be recommended just because it has one weak
    generic keyword - Tier B requires a genuinely strong (multi-category)
    signal.
    """
    relevance = _assess("Tender Membekal Stage", "Agency X", has_exact_mof_match=False)

    assert relevance.tier == TIER_C
    assert relevance.event_score == 40  # below the 60 threshold


def test_event_score_counts_distinct_categories_not_raw_keyword_count():
    """Three keyword hits, but all from the SAME taxonomy category
    (official_ceremony_protocol) - must NOT score as if there were 3
    independent signals. Distinct-category counting caps this at what a
    single concept is worth, preventing synonym-stuffing within one idea
    from artificially reaching Tier B.
    """
    relevance = _assess(
        "Istiadat, Sambutan dan Pelancaran Projek Kerajaan", "Agency X", has_exact_mof_match=False
    )

    assert relevance.event_score == 40
    assert relevance.tier == TIER_C
    assert set(relevance.matched_positive_keywords) == {"istiadat", "sambutan", "pelancaran"}


def test_two_distinct_categories_reaches_tier_b():
    """Two DIFFERENT concepts (roadshow logistics + print/branding) reach
    the Tier B bar even though this has fewer total keyword hits than the
    single-category 3-keyword case above - genuinely broader relevance is
    the real signal, not raw keyword count.
    """
    relevance = _assess(
        "Roadshow dan Percetakan Bahan Promosi", "Agency X", has_exact_mof_match=False
    )

    assert relevance.event_score == 60
    assert relevance.tier == TIER_B
    assert "roadshow" in relevance.matched_positive_keywords
    assert "percetakan" in relevance.matched_positive_keywords


def test_reason_field_explains_inclusion_and_exclusion():
    included = _assess("Roadshow dan Majlis Rasmi Pelancaran", "Agency", has_exact_mof_match=False)
    excluded = _assess("Perkhidmatan Keselamatan", "Agency", has_exact_mof_match=False)

    assert "strong event-service match" in included.reason.lower()
    assert "excluded" in excluded.reason.lower()
    assert "keselamatan" in excluded.reason.lower()


def test_word_boundary_matching_does_not_false_positive_on_substrings():
    # "tent" must not match inside "ketenteraman" (the real production bug)
    assert _contains_keyword("ketenteraman awam", "tent") is False
    # but a real, standalone mention still matches
    assert _contains_keyword("sewaan tent dan canopy", "tent") is True


def test_repair_maintenance_construction_negative_keywords_exclude():
    for phrase in ["repair", "maintenance", "construction"]:
        relevance = _assess(f"Kerja-kerja {phrase} bangunan", "Agency", has_exact_mof_match=False)
        assert relevance.tier == TIER_D
        assert phrase in relevance.detected_negative_keywords


def test_medical_supply_and_security_service_negative_keywords_exclude():
    relevance = _assess(
        "Tender for medical supply and security service", "Agency", has_exact_mof_match=False
    )
    assert relevance.tier == TIER_D
    assert "medical supply" in relevance.detected_negative_keywords
    assert "security service" in relevance.detected_negative_keywords


def test_expanded_negative_keywords_from_redesign_brief_exclude():
    for phrase in ["grass cutting", "vehicle maintenance", "office furniture", "laboratory equipment"]:
        relevance = _assess(f"Tender to supply {phrase}", "Agency", has_exact_mof_match=False)
        assert relevance.tier == TIER_D
        assert phrase in relevance.detected_negative_keywords


# --- Factor 3: Procurement Intent -------------------------------------------------


def test_procurement_intent_phrase_match_scores_high():
    score, evidence = assess_procurement_intent(
        "Perkhidmatan Mengurus Majlis Rasmi Pelancaran Produk Kerajaan",
        "Agency X",
        PROCUREMENT_PATTERNS,
    )

    assert score == PROCUREMENT_INTENT_PHRASE_SCORE
    assert "mengurus" in evidence
    assert "majlis" in evidence


def test_procurement_intent_verb_without_nearby_noun_scores_medium():
    score, evidence = assess_procurement_intent(
        "Perkhidmatan Menyediakan Bekalan Alat Tulis Pejabat", "Agency X", PROCUREMENT_PATTERNS
    )

    assert score == PROCUREMENT_INTENT_VERB_ONLY_SCORE
    assert "menyediakan" in evidence


def test_procurement_intent_no_verb_or_noun_scores_zero():
    score, evidence = assess_procurement_intent(
        "Tender Membekal Kertas A4", "Agency X", PROCUREMENT_PATTERNS
    )

    assert score == PROCUREMENT_INTENT_NO_SIGNAL_SCORE
    assert evidence == []
