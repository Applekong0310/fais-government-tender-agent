"""Tests for the config loader logic, using isolated fake config files."""

import pytest

from fais_agent.profile import loader


@pytest.fixture
def fake_config_dir(tmp_path):
    (tmp_path / "company_profile.yaml").write_text(
        """
company:
  name: "Test Co"
  registration_number: "123-A"
  main_industry: "Testing"
  address: "1 Test Street"
  phone: "012-3456789"
  email: "test@example.com"
  website: "https://example.com"

mof_certificate:
  valid_from: "2026-01-01"
  valid_to: "2029-01-01"
""",
        encoding="utf-8",
    )
    (tmp_path / "capabilities.yaml").write_text(
        """
capabilities:
  - id: sample_capability
    name: "Sample capability"
""",
        encoding="utf-8",
    )
    (tmp_path / "mof_codes.yaml").write_text(
        """
mof_codes:
  - code: "000001"
    description: "Sample MOF code"
""",
        encoding="utf-8",
    )
    (tmp_path / "tender_keywords.yaml").write_text(
        """
mof_code_keywords:
  "000001":
    - sample keyword
""",
        encoding="utf-8",
    )
    return tmp_path


def test_load_company_profile(fake_config_dir):
    profile = loader.load_company_profile(fake_config_dir)
    assert profile.name == "Test Co"
    assert profile.registration_number == "123-A"
    assert profile.mof_certificate.valid_from == "2026-01-01"
    assert profile.mof_certificate.valid_to == "2029-01-01"


def test_load_capabilities(fake_config_dir):
    capabilities = loader.load_capabilities(fake_config_dir)
    assert len(capabilities) == 1
    assert capabilities[0].id == "sample_capability"
    assert capabilities[0].name == "Sample capability"


def test_load_mof_codes(fake_config_dir):
    mof_codes = loader.load_mof_codes(fake_config_dir)
    assert len(mof_codes) == 1
    assert mof_codes[0].code == "000001"
    assert mof_codes[0].description == "Sample MOF code"


def test_load_tender_keywords(fake_config_dir):
    keywords = loader.load_tender_keywords(fake_config_dir)
    assert keywords == {"000001": ["sample keyword"]}


def test_missing_config_file_raises_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="company_profile.yaml"):
        loader.load_company_profile(tmp_path)
