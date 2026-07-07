"""Loads company profile, MOF codes, capabilities, and tender keywords from config/."""

from pathlib import Path

import yaml

from .models import Capability, CompanyProfile, MofCertificate, MofCode

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_DIR = PROJECT_ROOT / "config"


def _load_yaml(config_dir: Path, filename: str) -> dict:
    path = config_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_company_profile(config_dir: Path = DEFAULT_CONFIG_DIR) -> CompanyProfile:
    data = _load_yaml(config_dir, "company_profile.yaml")
    company = data["company"]
    cert = data["mof_certificate"]
    return CompanyProfile(
        name=company["name"],
        registration_number=company["registration_number"],
        main_industry=company["main_industry"],
        address=company["address"],
        phone=company["phone"],
        email=company["email"],
        website=company["website"],
        mof_certificate=MofCertificate(
            valid_from=cert["valid_from"],
            valid_to=cert["valid_to"],
        ),
    )


def load_capabilities(config_dir: Path = DEFAULT_CONFIG_DIR) -> list[Capability]:
    data = _load_yaml(config_dir, "capabilities.yaml")
    return [Capability(id=item["id"], name=item["name"]) for item in data["capabilities"]]


def load_mof_codes(config_dir: Path = DEFAULT_CONFIG_DIR) -> list[MofCode]:
    data = _load_yaml(config_dir, "mof_codes.yaml")
    return [
        MofCode(code=str(item["code"]), description=item["description"])
        for item in data["mof_codes"]
    ]


def load_tender_keywords(config_dir: Path = DEFAULT_CONFIG_DIR) -> dict[str, list[str]]:
    data = _load_yaml(config_dir, "tender_keywords.yaml")
    return {str(code): keywords for code, keywords in data["mof_code_keywords"].items()}
