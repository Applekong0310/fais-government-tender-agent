import pytest
import requests

from fais_agent.notifier.telegram_client import (
    TelegramAPIError,
    get_chat,
    get_me,
    send_telegram_document,
    send_telegram_message,
)


class _FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")


def _ok(result):
    return _FakeResponse({"ok": True, "result": result})


def _error(description, status_code=400):
    return _FakeResponse({"ok": False, "description": description}, status_code=status_code)


def test_send_telegram_message_posts_to_correct_url_and_payload(monkeypatch):
    captured = {}

    def fake_post(url, json, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return _ok({"message_id": 1})

    monkeypatch.setattr(requests, "post", fake_post)

    result = send_telegram_message("BOTTOKEN", "12345", "hello world")

    assert captured["url"] == "https://api.telegram.org/botBOTTOKEN/sendMessage"
    assert captured["json"] == {"chat_id": "12345", "text": "hello world"}
    assert captured["timeout"] == 15
    assert result == {"message_id": 1}


def test_send_telegram_message_raises_telegram_api_error_with_description(monkeypatch):
    monkeypatch.setattr(
        requests, "post", lambda *a, **k: _error("Bad Request: chat not found")
    )

    with pytest.raises(TelegramAPIError, match="chat not found"):
        send_telegram_message("BOTTOKEN", "12345", "hello world")


def test_get_me_returns_bot_info(monkeypatch):
    captured = {}

    def fake_get(url, params, timeout):
        captured["url"] = url
        return _ok({"id": 1, "username": "fais_bot"})

    monkeypatch.setattr(requests, "get", fake_get)

    bot_info = get_me("BOTTOKEN")

    assert captured["url"] == "https://api.telegram.org/botBOTTOKEN/getMe"
    assert bot_info["username"] == "fais_bot"


def test_get_me_raises_on_invalid_token(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *a, **k: _error("Unauthorized", status_code=401))

    with pytest.raises(TelegramAPIError, match="Unauthorized"):
        get_me("BADTOKEN")


def test_get_chat_returns_chat_info(monkeypatch):
    captured = {}

    def fake_get(url, params, timeout):
        captured["url"] = url
        captured["params"] = params
        return _ok({"id": 999, "first_name": "Apple"})

    monkeypatch.setattr(requests, "get", fake_get)

    chat_info = get_chat("BOTTOKEN", "999")

    assert captured["url"] == "https://api.telegram.org/botBOTTOKEN/getChat"
    assert captured["params"] == {"chat_id": "999"}
    assert chat_info["first_name"] == "Apple"


def test_get_chat_raises_when_chat_not_found(monkeypatch):
    monkeypatch.setattr(
        requests, "get", lambda *a, **k: _error("Bad Request: chat not found")
    )

    with pytest.raises(TelegramAPIError, match="chat not found"):
        get_chat("BOTTOKEN", "999")


def test_non_json_response_raises_telegram_api_error(monkeypatch):
    class _BrokenResponse:
        status_code = 502

        def json(self):
            raise ValueError("not json")

        def raise_for_status(self):
            raise requests.HTTPError("502 error")

    monkeypatch.setattr(requests, "get", lambda *a, **k: _BrokenResponse())

    with pytest.raises(requests.HTTPError):
        get_me("BOTTOKEN")


def test_send_telegram_document_posts_multipart_with_file_and_caption(tmp_path, monkeypatch):
    file_path = tmp_path / "report.pdf"
    file_path.write_bytes(b"%PDF-1.4 fake content")

    captured = {}

    def fake_post(url, data, files, timeout):
        captured["url"] = url
        captured["data"] = data
        captured["files"] = files
        captured["timeout"] = timeout
        return _ok({"message_id": 42})

    monkeypatch.setattr(requests, "post", fake_post)

    result = send_telegram_document("BOTTOKEN", "12345", file_path, caption="Executive Report (PDF)")

    assert captured["url"] == "https://api.telegram.org/botBOTTOKEN/sendDocument"
    assert captured["data"] == {"chat_id": "12345", "caption": "Executive Report (PDF)"}
    assert captured["files"]["document"][0] == "report.pdf"
    assert result == {"message_id": 42}


def test_send_telegram_document_without_caption_omits_it(tmp_path, monkeypatch):
    file_path = tmp_path / "report.xlsx"
    file_path.write_bytes(b"fake xlsx content")

    captured = {}

    def fake_post(url, data, files, timeout):
        captured["data"] = data
        return _ok({"message_id": 1})

    monkeypatch.setattr(requests, "post", fake_post)

    send_telegram_document("BOTTOKEN", "12345", file_path)

    assert captured["data"] == {"chat_id": "12345"}


def test_send_telegram_document_raises_telegram_api_error_with_description(tmp_path, monkeypatch):
    file_path = tmp_path / "report.pdf"
    file_path.write_bytes(b"fake")

    monkeypatch.setattr(requests, "post", lambda *a, **k: _error("Bad Request: file too large"))

    with pytest.raises(TelegramAPIError, match="file too large"):
        send_telegram_document("BOTTOKEN", "12345", file_path)
