from fais_agent.matcher.config import (
    ProcurementIntentPatterns,
    load_capability_concept_map,
    load_event_taxonomy,
    load_negative_keywords,
    load_procurement_intent_patterns,
)


def test_load_negative_keywords_from_fake_dir(tmp_path):
    (tmp_path / "negative_keywords.yaml").write_text(
        "negative_keywords:\n  - uniform\n  - cleaning\n",
        encoding="utf-8",
    )
    assert load_negative_keywords(tmp_path) == ["uniform", "cleaning"]


def test_load_event_taxonomy_from_fake_dir(tmp_path):
    (tmp_path / "event_taxonomy.yaml").write_text(
        """
categories:
  roadshow_exhibition_booth:
    keywords: ["roadshow", "exhibition"]
  audio_visual_stage_production:
    keywords: ["audio visual", "stage"]
""",
        encoding="utf-8",
    )
    taxonomy = load_event_taxonomy(tmp_path)
    assert taxonomy == {
        "roadshow_exhibition_booth": ["roadshow", "exhibition"],
        "audio_visual_stage_production": ["audio visual", "stage"],
    }


def test_load_procurement_intent_patterns_from_fake_dir(tmp_path):
    (tmp_path / "procurement_intent_patterns.yaml").write_text(
        """
procurement_verbs: ["mengurus", "manage"]
event_nouns: ["majlis", "event"]
max_word_gap: 4
""",
        encoding="utf-8",
    )
    patterns = load_procurement_intent_patterns(tmp_path)
    assert patterns == ProcurementIntentPatterns(
        verbs=["mengurus", "manage"], nouns=["majlis", "event"], max_word_gap=4
    )


def test_load_capability_concept_map_from_fake_dir(tmp_path):
    (tmp_path / "capability_concept_map.yaml").write_text(
        """
capability_concept_map:
  audio_visual:
    mof_codes: ["221304"]
    keywords: ["audio visual", "sistem bunyi"]
""",
        encoding="utf-8",
    )
    concept_map = load_capability_concept_map(tmp_path)
    assert concept_map == {
        "audio_visual": {"mof_codes": ["221304"], "keywords": ["audio visual", "sistem bunyi"]}
    }


def test_real_matcher_config_files_load_without_error():
    negative_keywords = load_negative_keywords()
    taxonomy = load_event_taxonomy()
    patterns = load_procurement_intent_patterns()
    concept_map = load_capability_concept_map()

    assert "uniform" in negative_keywords
    assert "roadshow_exhibition_booth" in taxonomy
    assert "mengurus" in patterns.verbs
    assert "majlis" in patterns.nouns
    assert "audio_visual" in concept_map
