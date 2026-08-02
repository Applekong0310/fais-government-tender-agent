"""Tests the matching engine against the REAL config (mof_codes.yaml,
tender_keywords.yaml) to catch mismatches between our actual data and the
matching logic - not just the isolated logic tested in test_engine.py.
"""

from fais_agent.matcher.config import load_negative_keywords
from fais_agent.matcher.engine import match_tender
from fais_agent.matcher.models import MATCH_TYPE_EXACT_MOF_CODE, MATCH_TYPE_KEYWORD
from fais_agent.monitor.models import TenderListing
from fais_agent.profile import load_mof_codes, load_tender_keywords

NEGATIVE_KEYWORDS = load_negative_keywords()


def test_real_config_exact_match_for_registered_code():
    our_codes = load_mof_codes()
    keywords = load_tender_keywords()

    listing = TenderListing(
        source_id="myprocurement",
        tender_ref="myprocurement:QTX",
        title="TENDER FOR STAGE SETUP SERVICES",
        agency="Some Ministry",
        mof_code="221305",
    )
    match = match_tender(listing, our_codes, keywords, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_EXACT_MOF_CODE
    assert match.score == 100
    assert match.matched_mof_code == "221305"


def test_real_config_keyword_match_without_mof_code():
    our_codes = load_mof_codes()
    keywords = load_tender_keywords()

    listing = TenderListing(
        source_id="eperolehan",
        tender_ref="eperolehan:abcd",
        title="PEROLEHAN PERKHIDMATAN EVENT SETUP UNTUK KARNIVAL SUKAN NEGERI",
        agency="Jabatan Belia dan Sukan",
        mof_code=None,
    )
    match = match_tender(listing, our_codes, keywords, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_KEYWORD
    assert match.matched_mof_code == "221305"
    assert 0 < match.score < 100


def test_real_config_exact_match_within_comma_separated_kod_bidang():
    # Real-world case observed on MyProcurement: "Kod Bidang" can be a
    # comma-separated list of several fields for one tender.
    our_codes = load_mof_codes()
    keywords = load_tender_keywords()

    listing = TenderListing(
        source_id="myprocurement",
        tender_ref="myprocurement:QTY",
        title="NAIK TARAF DAN HIASAN DALAMAN PEJABAT",
        agency="Kementerian Pertahanan",
        mof_code="010302, 010601, 020101, 210101, 210104, 210105, 210108, 221401",
    )
    match = match_tender(listing, our_codes, keywords, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_EXACT_MOF_CODE
    assert match.score == 100
    assert match.matched_mof_code == "221401"


def test_real_config_irrelevant_tender_scores_zero():
    our_codes = load_mof_codes()
    keywords = load_tender_keywords()

    listing = TenderListing(
        source_id="eperolehan",
        tender_ref="eperolehan:zzzz",
        title="PEMBEKALAN UBAT-UBATAN UNTUK HOSPITAL",
        agency="Kementerian Kesihatan",
        mof_code=None,
    )
    match = match_tender(listing, our_codes, keywords, NEGATIVE_KEYWORDS)

    assert match.score == 0
