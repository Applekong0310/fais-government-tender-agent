from fais_agent.matcher.config import load_negative_keywords
from fais_agent.matcher.engine import match_tender, match_tenders
from fais_agent.matcher.models import (
    MATCH_TYPE_EXACT_MOF_CODE,
    MATCH_TYPE_KEYWORD,
    MATCH_TYPE_NO_MATCH,
)
from fais_agent.monitor.models import TenderListing
from fais_agent.profile.models import MofCode

OUR_MOF_CODES = [
    MofCode(code="221305", description="Stage / exhibition / carnival / event setup"),
    MofCode(code="221304", description="Audio visual"),
]

KEYWORD_MAP = {
    "221305": ["stage setup", "exhibition setup", "carnival setup"],
    "221304": ["audio visual", "av equipment"],
}

NEGATIVE_KEYWORDS = load_negative_keywords()


def _listing(**overrides):
    defaults = dict(
        source_id="test",
        tender_ref="test:1",
        title="Sample tender",
        agency="Sample Agency",
        mof_code=None,
    )
    defaults.update(overrides)
    return TenderListing(**defaults)


def test_exact_mof_code_match_scores_100():
    listing = _listing(mof_code="221305", title="TENDER FOR STAGE SETUP")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_EXACT_MOF_CODE
    assert match.score == 100
    assert match.matched_mof_code == "221305"
    assert match.matched_mof_codes == ["221305"]
    assert match.matched_mof_description == "Stage / exhibition / carnival / event setup"
    assert "Exact MOF code match" in match.reason


def test_mof_code_present_but_not_registered_scores_zero():
    listing = _listing(mof_code="999999", title="TENDER FOR SOMETHING ELSE")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_NO_MATCH
    assert match.score == 0
    assert match.matched_mof_code is None
    assert "999999" in match.reason


def test_exact_match_finds_registered_code_within_comma_separated_list():
    # MyProcurement's "Kod Bidang" can list several fields for one tender,
    # e.g. "010302, 010601, 221401" - one of ours may be buried in there.
    listing = _listing(mof_code="010302, 010601, 020101, 221305", title="MIXED SCOPE TENDER")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_EXACT_MOF_CODE
    assert match.score == 100
    assert match.matched_mof_code == "221305"
    assert match.matched_mof_codes == ["221305"]
    assert "221305" in match.reason


def test_exact_match_multiple_registered_codes_lists_all_of_them():
    listing = _listing(mof_code="221305, 221304, 020101", title="MULTI-SCOPE TENDER")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_EXACT_MOF_CODE
    assert match.matched_mof_codes == ["221305", "221304"]
    assert match.matched_mof_code == "221305"  # primary = first matched


def test_exact_match_none_of_comma_separated_codes_registered_scores_zero():
    listing = _listing(mof_code="010302, 010601, 020101", title="UNRELATED SCOPE TENDER")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_NO_MATCH
    assert match.score == 0


def test_mof_code_present_skips_keyword_fallback_even_if_title_matches():
    # Title contains "audio visual" keywords, but the tender's OWN mof_code
    # is authoritative and doesn't match ours - no keyword fallback allowed.
    listing = _listing(mof_code="999999", title="AUDIO VISUAL EQUIPMENT TENDER")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_NO_MATCH
    assert match.score == 0


def test_keyword_match_when_no_mof_code_available():
    listing = _listing(mof_code=None, title="TENDER FOR STAGE SETUP AT NATIONAL EVENT")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_KEYWORD
    assert match.matched_mof_code == "221305"
    assert "stage setup" in match.matched_keywords
    assert 0 < match.score < 100
    assert "keyword" in match.reason.lower()


def test_keyword_match_more_hits_scores_higher():
    single_hit = _listing(mof_code=None, title="TENDER FOR STAGE SETUP ONLY")
    multi_hit = _listing(
        mof_code=None, title="TENDER FOR STAGE SETUP, EXHIBITION SETUP AND CARNIVAL SETUP"
    )

    single_match = match_tender(single_hit, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)
    multi_match = match_tender(multi_hit, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert multi_match.score > single_match.score
    assert multi_match.score <= 85  # keyword matches never reach exact-match confidence


def test_no_mof_code_and_no_keyword_hits_scores_zero():
    listing = _listing(mof_code=None, title="COMPLETELY UNRELATED PROCUREMENT")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_NO_MATCH
    assert match.score == 0
    assert match.matched_keywords == []


def test_negative_keyword_vetoes_a_keyword_match_even_with_positive_hits():
    # "stage setup" keyword hits would normally match 221305, but a
    # negative keyword (uniform-related work, not our event-services
    # scope) must reject the match outright regardless.
    listing = _listing(
        mof_code=None,
        title="STAGE SETUP CREW UNIFORM AND PAKAIAN SERAGAM TENDER",
    )
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_NO_MATCH
    assert match.score == 0
    assert "excluded" in match.reason.lower()
    assert "uniform" in match.reason.lower() or "pakaian" in match.reason.lower()


def test_negative_keyword_does_not_veto_an_exact_mof_code_match():
    # Tier A (exact MOF code, authoritative) is not affected by the
    # keyword-based negative-keyword veto at all - that veto only applies
    # to the keyword-fallback path.
    listing = _listing(mof_code="221305", title="STAGE SETUP AND CLEANING PEMBERSIHAN TENDER")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert match.match_type == MATCH_TYPE_EXACT_MOF_CODE
    assert match.score == 100


def test_negative_keyword_uses_word_boundary_matching_not_naive_substring():
    # Regression test for the real production false positive: a naive
    # `keyword in haystack` substring check would incorrectly reject any
    # tender whose text happens to contain a negative keyword as a
    # substring of an unrelated word. None of our negative keywords are
    # short enough to realistically collide, but this confirms the same
    # word-boundary-aware matching used for positive keywords also
    # protects the negative-keyword veto.
    listing = _listing(mof_code=None, title="STAGE SETUP UNTUK MAJLIS KETENTERAMAN AWAM")
    match = match_tender(listing, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    # no negative keyword ("keselamatan" etc.) actually appears as a whole
    # word here, so the keyword match should proceed normally
    assert match.match_type == MATCH_TYPE_KEYWORD
    assert match.matched_mof_code == "221305"


def test_match_tenders_preserves_order_and_count():
    listings = [
        _listing(tender_ref="a", mof_code="221305"),
        _listing(tender_ref="b", mof_code=None, title="NOTHING RELEVANT HERE"),
        _listing(tender_ref="c", mof_code=None, title="AUDIO VISUAL SUPPLY"),
    ]
    matches = match_tenders(listings, OUR_MOF_CODES, KEYWORD_MAP, NEGATIVE_KEYWORDS)

    assert [m.tender_ref for m in matches] == ["a", "b", "c"]
    assert matches[0].score == 100
    assert matches[1].score == 0
    assert matches[2].matched_mof_code == "221304"
