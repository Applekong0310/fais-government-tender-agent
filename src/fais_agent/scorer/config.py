"""Loads optional agency preferences from config/agency_preferences.yaml, and
ScoringContext - the single bundle of every input the 10-factor opportunity
scoring engine (scorer/engine.py) needs, loaded once per run.
"""

from dataclasses import dataclass
from pathlib import Path

import yaml

from ..intelligence.competitor_intelligence import (
    CompetitorIntelligence,
    load_competitor_intelligence,
)
from ..intelligence.history_store import (
    DEFAULT_HISTORY_PATH,
    HistoricalTenderRecord,
    load_history,
)
from ..knowledge.models import EMPTY_KNOWLEDGE_BASE, CompanyKnowledgeBase
from ..knowledge.service import DEFAULT_KNOWLEDGE_DIR, load_knowledge_base
from ..matcher.config import (
    ProcurementIntentPatterns,
    load_capability_concept_map,
    load_event_taxonomy,
    load_negative_keywords,
    load_procurement_intent_patterns,
)
from ..profile.loader import load_capabilities
from ..profile.models import Capability

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "config"


@dataclass(frozen=True)
class AgencyPreferences:
    preferred_agencies: list[str]
    avoid_agencies: list[str]


def load_agency_preferences(config_dir: Path = DEFAULT_CONFIG_DIR) -> AgencyPreferences:
    path = config_dir / "agency_preferences.yaml"
    if not path.exists():
        return AgencyPreferences(preferred_agencies=[], avoid_agencies=[])

    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    return AgencyPreferences(
        preferred_agencies=[a.upper() for a in (data.get("preferred_agencies") or [])],
        avoid_agencies=[a.upper() for a in (data.get("avoid_agencies") or [])],
    )


@dataclass(frozen=True)
class ScoringContext:
    """Every input the 10-factor scoring engine needs, bundled together so
    score_opportunity() takes one argument instead of a growing positional
    list. Every field except knowledge_base is required (no silent
    defaults) - a caller must deliberately supply real data for each
    factor rather than quietly degrading to "no signal". knowledge_base
    defaults to EMPTY_KNOWLEDGE_BASE because "no documents on file yet" is
    itself a legitimate real state, not a missing-input shortcut.
    """

    capabilities: list[Capability]
    agency_preferences: AgencyPreferences
    capability_concept_map: dict[str, dict]
    negative_keywords: list[str]
    event_taxonomy: dict[str, list[str]]
    procurement_intent_patterns: ProcurementIntentPatterns
    competitor_intel: CompetitorIntelligence
    history: list[HistoricalTenderRecord]
    knowledge_base: CompanyKnowledgeBase = EMPTY_KNOWLEDGE_BASE


def load_scoring_context(
    config_dir: Path = DEFAULT_CONFIG_DIR,
    knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR,
    history_path: Path = DEFAULT_HISTORY_PATH,
) -> ScoringContext:
    return ScoringContext(
        capabilities=load_capabilities(config_dir),
        agency_preferences=load_agency_preferences(config_dir),
        capability_concept_map=load_capability_concept_map(config_dir),
        negative_keywords=load_negative_keywords(config_dir),
        event_taxonomy=load_event_taxonomy(config_dir),
        procurement_intent_patterns=load_procurement_intent_patterns(config_dir),
        competitor_intel=load_competitor_intelligence(config_dir),
        history=load_history(history_path),
        knowledge_base=load_knowledge_base(knowledge_dir),
    )
