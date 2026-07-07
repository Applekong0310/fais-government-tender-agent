"""Tests that validate the REAL config/ files used by the running system.

These catch typos or structural mistakes in the actual data, not just the
loader logic.
"""

from fais_agent.profile import (
    load_capabilities,
    load_company_profile,
    load_mof_codes,
    load_tender_keywords,
)


def test_real_company_profile_loads():
    profile = load_company_profile()
    assert profile.name == "FAIS PROJECT SDN. BHD."
    assert profile.registration_number == "1578802-D / 202401032954"
    assert profile.mof_certificate.valid_from == "2026-07-01"
    assert profile.mof_certificate.valid_to == "2029-06-30"


def test_real_capabilities_load_and_are_unique():
    capabilities = load_capabilities()
    assert len(capabilities) == 18
    ids = [c.id for c in capabilities]
    assert len(ids) == len(set(ids)), "capability ids must be unique"


def test_real_mof_codes_load_and_are_unique():
    mof_codes = load_mof_codes()
    assert len(mof_codes) == 11
    codes = [m.code for m in mof_codes]
    assert len(codes) == len(set(codes)), "MOF codes must be unique"
    # Leading zeros must survive YAML parsing (e.g. "030201", not 30201)
    assert "030201" in codes
    assert "010401" in codes


def test_real_tender_keywords_cover_every_mof_code():
    mof_codes = {m.code for m in load_mof_codes()}
    keywords = load_tender_keywords()
    assert set(keywords.keys()) == mof_codes, (
        "every MOF code should have at least a starter keyword list"
    )
    for code, words in keywords.items():
        assert len(words) > 0, f"MOF code {code} has no keywords"
