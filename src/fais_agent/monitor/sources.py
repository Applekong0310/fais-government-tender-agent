"""Loads configured tender sources from config/tender_sources.yaml."""

from dataclasses import dataclass
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "config"


@dataclass(frozen=True)
class TenderSource:
    id: str
    name: str
    url: str
    parser: str
    enabled: bool = True
    api_url: str | None = None
    pdf_generate_url: str | None = None
    max_pages: int = 1
    items_per_page: int = 20


def load_tender_sources(config_dir: Path = DEFAULT_CONFIG_DIR) -> list[TenderSource]:
    path = config_dir / "tender_sources.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    return [
        TenderSource(
            id=item["id"],
            name=item["name"],
            url=item["url"],
            parser=item["parser"],
            enabled=item.get("enabled", True),
            api_url=item.get("api_url"),
            pdf_generate_url=item.get("pdf_generate_url"),
            max_pages=item.get("max_pages", 1),
            items_per_page=item.get("items_per_page", 20),
        )
        for item in data["sources"]
    ]
