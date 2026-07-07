"""Loads optional agency preferences from config/agency_preferences.yaml."""

from dataclasses import dataclass
from pathlib import Path

import yaml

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
