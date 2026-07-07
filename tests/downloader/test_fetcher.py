import pytest

from fais_agent.downloader.fetcher import _extract_csrf_token


def test_extract_csrf_token_found():
    html = '<meta name="csrf-token" content="abc123">'
    assert _extract_csrf_token(html) == "abc123"


def test_extract_csrf_token_missing_raises():
    with pytest.raises(RuntimeError):
        _extract_csrf_token("<html><head></head></html>")
