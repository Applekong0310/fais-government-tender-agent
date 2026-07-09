"""Raw Telegram Bot API access - HTTP calls only, no retry/error-suppression
logic here (that lives in service.py/wizard.py, same split as the
downloader's fetcher.py).
"""

from pathlib import Path

import requests

TELEGRAM_API_BASE = "https://api.telegram.org"
REQUEST_TIMEOUT_SECONDS = 15
DOCUMENT_REQUEST_TIMEOUT_SECONDS = 60


class TelegramAPIError(RuntimeError):
    """Telegram responded but rejected the request (ok: false) - the message
    is Telegram's own "description" field, e.g. "Unauthorized" for a bad
    bot token or "Bad Request: chat not found" for a bad chat ID, so
    callers can explain the failure instead of showing a raw stack trace.
    """


def _call(
    method: str,
    bot_token: str,
    *,
    params: dict | None = None,
    json_body: dict | None = None,
) -> dict:
    url = f"{TELEGRAM_API_BASE}/bot{bot_token}/{method}"
    if json_body is not None:
        response = requests.post(url, json=json_body, timeout=REQUEST_TIMEOUT_SECONDS)
    else:
        response = requests.get(url, params=params or {}, timeout=REQUEST_TIMEOUT_SECONDS)

    try:
        payload = response.json()
    except ValueError:
        response.raise_for_status()
        raise TelegramAPIError(
            f"Telegram returned a non-JSON response (HTTP {response.status_code})."
        )

    if not payload.get("ok", False):
        description = payload.get(
            "description", f"Telegram API error (HTTP {response.status_code})."
        )
        raise TelegramAPIError(description)

    return payload["result"]


def get_me(bot_token: str) -> dict:
    """Calls Telegram's getMe - the standard way to check a bot token is
    valid. Returns the bot's own info (id, username, ...) on success.
    """
    return _call("getMe", bot_token)


def get_chat(bot_token: str, chat_id: str) -> dict:
    """Calls Telegram's getChat - confirms the chat ID is valid and this
    bot can see it (the bot must have received at least one message from
    that chat first, or it returns "chat not found").
    """
    return _call("getChat", bot_token, params={"chat_id": chat_id})


def send_telegram_message(bot_token: str, chat_id: str, text: str) -> dict:
    """Sends a plain-text message via the Telegram Bot API's sendMessage
    endpoint. Raises TelegramAPIError (Telegram rejected it) or a
    requests.RequestException (network/connection failure) - callers
    decide how to handle that (service.py catches it so a failed
    notification never crashes the daily report pipeline).
    """
    return _call("sendMessage", bot_token, json_body={"chat_id": chat_id, "text": text})


def send_telegram_document(
    bot_token: str, chat_id: str, file_path: Path, caption: str | None = None
) -> dict:
    """Sends a local file as a document attachment via the Bot API's
    sendDocument endpoint (multipart upload) - used to send the Executive
    Report as a real PDF/Excel file instead of a meaningless (and
    machine-revealing) local file path as plain text.

    Raises TelegramAPIError/requests.RequestException the same way
    send_telegram_message does - callers decide how to handle that.
    """
    url = f"{TELEGRAM_API_BASE}/bot{bot_token}/sendDocument"
    data = {"chat_id": chat_id}
    if caption:
        data["caption"] = caption

    with file_path.open("rb") as f:
        response = requests.post(
            url,
            data=data,
            files={"document": (file_path.name, f)},
            timeout=DOCUMENT_REQUEST_TIMEOUT_SECONDS,
        )

    try:
        payload = response.json()
    except ValueError:
        response.raise_for_status()
        raise TelegramAPIError(
            f"Telegram returned a non-JSON response (HTTP {response.status_code})."
        )

    if not payload.get("ok", False):
        description = payload.get(
            "description", f"Telegram API error (HTTP {response.status_code})."
        )
        raise TelegramAPIError(description)

    return payload["result"]
