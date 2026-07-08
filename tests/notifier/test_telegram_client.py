import pytest
import requests

from fais_agent.notifier.telegram_client import send_telegram_message


class _FakeResponse:
    def __init__(self, status_code=200):
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")


def test_send_telegram_message_posts_to_correct_url_and_payload(monkeypatch):
    captured = {}

    def fake_post(url, json, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return _FakeResponse(200)

    monkeypatch.setattr(requests, "post", fake_post)

    send_telegram_message("BOTTOKEN", "12345", "hello world")

    assert captured["url"] == "https://api.telegram.org/botBOTTOKEN/sendMessage"
    assert captured["json"] == {"chat_id": "12345", "text": "hello world"}
    assert captured["timeout"] == 15


def test_send_telegram_message_raises_on_http_error(monkeypatch):
    monkeypatch.setattr(requests, "post", lambda *a, **k: _FakeResponse(401))

    with pytest.raises(requests.HTTPError):
        send_telegram_message("BOTTOKEN", "12345", "hello world")
