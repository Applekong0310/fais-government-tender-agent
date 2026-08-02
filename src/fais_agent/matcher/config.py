"""Loads the matching-signal config files that support the richer, 10-factor
tender evaluation model: negative keywords, the event-industry taxonomy,
procurement-intent phrase patterns, and the capability concept map.

Mirrors profile/loader.py's/scorer/config.py's existing "hand-edited YAML
under config/, no secrets" loading pattern.
"""

from dataclasses import dataclass
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "config"


def _load_yaml(config_dir: Path, filename: str) -> dict:
    path = config_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@dataclass(frozen=True)
class ProcurementIntentPatterns:
    """Verb+noun phrase-pattern signal for Factor 3 (Procurement Intent) -
    see config/procurement_intent_patterns.yaml for the rationale.
    """

    verbs: list[str]
    nouns: list[str]
    max_word_gap: int


def load_negative_keywords(config_dir: Path = DEFAULT_CONFIG_DIR) -> list[str]:
    data = _load_yaml(config_dir, "negative_keywords.yaml")
    return list(data.get("negative_keywords") or [])


def load_event_taxonomy(config_dir: Path = DEFAULT_CONFIG_DIR) -> dict[str, list[str]]:
    """Returns {category_name: [keywords]} - see config/event_taxonomy.yaml."""
    data = _load_yaml(config_dir, "event_taxonomy.yaml")
    categories = data.get("categories") or {}
    return {name: list(entry.get("keywords") or []) for name, entry in categories.items()}


def load_procurement_intent_patterns(
    config_dir: Path = DEFAULT_CONFIG_DIR,
) -> ProcurementIntentPatterns:
    data = _load_yaml(config_dir, "procurement_intent_patterns.yaml")
    return ProcurementIntentPatterns(
        verbs=list(data.get("procurement_verbs") or []),
        nouns=list(data.get("event_nouns") or []),
        max_word_gap=int(data.get("max_word_gap", 6)),
    )


def load_capability_concept_map(config_dir: Path = DEFAULT_CONFIG_DIR) -> dict[str, dict]:
    """Returns {capability_id: {"mof_codes": [...], "keywords": [...]}} -
    see config/capability_concept_map.yaml.
    """
    data = _load_yaml(config_dir, "capability_concept_map.yaml")
    return dict(data.get("capability_concept_map") or {})
