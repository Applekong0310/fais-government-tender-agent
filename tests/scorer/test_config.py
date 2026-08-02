from fais_agent.scorer.config import ScoringContext, load_agency_preferences, load_scoring_context


def test_load_agency_preferences_from_fake_dir(tmp_path):
    (tmp_path / "agency_preferences.yaml").write_text(
        """
preferred_agencies:
  - Ministry Of Good Payers
avoid_agencies:
  - Ministry Of Slow Payers
""",
        encoding="utf-8",
    )
    prefs = load_agency_preferences(tmp_path)
    assert prefs.preferred_agencies == ["MINISTRY OF GOOD PAYERS"]
    assert prefs.avoid_agencies == ["MINISTRY OF SLOW PAYERS"]


def test_load_agency_preferences_missing_file_returns_empty(tmp_path):
    prefs = load_agency_preferences(tmp_path)
    assert prefs.preferred_agencies == []
    assert prefs.avoid_agencies == []


def test_real_agency_preferences_load_without_error():
    prefs = load_agency_preferences()
    assert isinstance(prefs.preferred_agencies, list)
    assert isinstance(prefs.avoid_agencies, list)


def _write_minimal_scoring_config(config_dir):
    (config_dir / "capabilities.yaml").write_text(
        "capabilities:\n  - id: audio_visual\n    name: Audio visual\n", encoding="utf-8"
    )
    (config_dir / "agency_preferences.yaml").write_text(
        "preferred_agencies: []\navoid_agencies: []\n", encoding="utf-8"
    )
    (config_dir / "capability_concept_map.yaml").write_text(
        'capability_concept_map:\n  audio_visual:\n    mof_codes: ["221304"]\n'
        '    keywords: ["audio visual"]\n',
        encoding="utf-8",
    )
    (config_dir / "negative_keywords.yaml").write_text(
        "negative_keywords:\n  - uniform\n", encoding="utf-8"
    )
    (config_dir / "event_taxonomy.yaml").write_text(
        'categories:\n  audio_visual_stage_production:\n    keywords: ["audio visual"]\n',
        encoding="utf-8",
    )
    (config_dir / "procurement_intent_patterns.yaml").write_text(
        'procurement_verbs: ["manage"]\nevent_nouns: ["event"]\nmax_word_gap: 6\n',
        encoding="utf-8",
    )
    (config_dir / "competitor_intelligence.yaml").write_text(
        "known_competitors: []\nlow_competition_mof_codes: []\nhigh_competition_mof_codes: []\n",
        encoding="utf-8",
    )


def test_load_scoring_context_from_fake_dirs(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    _write_minimal_scoring_config(config_dir)
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    history_path = tmp_path / "data" / "history" / "tender_history.jsonl"

    context = load_scoring_context(
        config_dir=config_dir, knowledge_dir=knowledge_dir, history_path=history_path
    )

    assert isinstance(context, ScoringContext)
    assert context.capabilities[0].id == "audio_visual"
    assert "audio_visual" in context.capability_concept_map
    assert context.negative_keywords == ["uniform"]
    assert "audio_visual_stage_production" in context.event_taxonomy
    assert context.procurement_intent_patterns.verbs == ["manage"]
    assert context.competitor_intel.known_competitors == []
    assert context.history == []  # history_path doesn't exist yet
    assert context.knowledge_base.cidb_certificates.has_documents is False


def test_real_scoring_context_loads_without_error():
    context = load_scoring_context()
    assert len(context.capabilities) > 0
    assert len(context.capability_concept_map) > 0
    assert "uniform" in context.negative_keywords
    assert isinstance(context.history, list)
