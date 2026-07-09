from fais_agent.matcher.relevance import (
    STRONG_EVENT_THRESHOLD,
    TIER_A,
    TIER_B,
    TIER_C,
    TIER_D,
    _contains_keyword,
    assess_relevance,
)


def test_uniform_tender_is_excluded():
    relevance = assess_relevance(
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
    relevance = assess_relevance(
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
    relevance = assess_relevance(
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
    relevance = assess_relevance(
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
    relevance = assess_relevance(
        "Membekal Cenderamata",
        "Agency X",
        has_exact_mof_match=False,
    )

    assert relevance.tier == TIER_C
    assert relevance.qualifies_for_manual_review is False
    assert relevance.event_score < STRONG_EVENT_THRESHOLD
    assert "cenderamata" in relevance.matched_positive_keywords


def test_souvenir_with_event_or_corporate_context_is_included():
    relevance = assess_relevance(
        "Membekal Cenderamata untuk Majlis Korporat Syarikat",
        "Agency X",
        has_exact_mof_match=False,
    )

    assert relevance.tier == TIER_B
    assert relevance.qualifies_for_manual_review is True
    assert "cenderamata" in relevance.matched_positive_keywords
    assert "majlis" in relevance.matched_positive_keywords


def test_exact_mof_match_is_always_tier_a_and_included():
    relevance = assess_relevance(
        "Some completely generic title with no keywords at all",
        "Some Agency",
        has_exact_mof_match=True,
    )

    assert relevance.tier == TIER_A
    assert relevance.qualifies_for_manual_review is True


def test_exact_mof_match_overrides_negative_keyword_but_notes_it():
    """Tier A is authoritative (the government portal told us the tender's
    official category) - a negative keyword must not exclude it, but
    should still be recorded/mentioned for transparency.
    """
    relevance = assess_relevance(
        "Perkhidmatan Pembersihan dan Penyelenggaraan",
        "Agency X",
        has_exact_mof_match=True,
    )

    assert relevance.tier == TIER_A
    assert relevance.qualifies_for_manual_review is True
    assert "pembersihan" in relevance.detected_negative_keywords
    assert "overridden" in relevance.reason.lower()


def test_no_signal_at_all_is_tier_d():
    relevance = assess_relevance(
        "Tender Membekal Alat Ganti Kenderaan",
        "Agency X",
        has_exact_mof_match=False,
    )

    assert relevance.tier == TIER_D
    assert relevance.qualifies_for_manual_review is False
    assert relevance.event_score == 0
    assert relevance.matched_positive_keywords == []
    assert relevance.detected_negative_keywords == []


def test_single_weak_keyword_is_tier_c_not_tier_b():
    """A tender should NOT be recommended just because it has one weak
    generic keyword - Tier B requires a genuinely strong (multi-keyword)
    signal.
    """
    relevance = assess_relevance("Tender Membekal Stage", "Agency X", has_exact_mof_match=False)

    assert relevance.tier == TIER_C
    assert relevance.event_score == 40  # below the 60 threshold


def test_reason_field_explains_inclusion_and_exclusion():
    included = assess_relevance("Roadshow dan Pameran", "Agency", has_exact_mof_match=False)
    excluded = assess_relevance("Perkhidmatan Keselamatan", "Agency", has_exact_mof_match=False)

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
        relevance = assess_relevance(f"Kerja-kerja {phrase} bangunan", "Agency", has_exact_mof_match=False)
        assert relevance.tier == TIER_D
        assert phrase in relevance.detected_negative_keywords


def test_medical_supply_and_security_service_negative_keywords_exclude():
    relevance = assess_relevance(
        "Tender for medical supply and security service", "Agency", has_exact_mof_match=False
    )
    assert relevance.tier == TIER_D
    assert "medical supply" in relevance.detected_negative_keywords
    assert "security service" in relevance.detected_negative_keywords
