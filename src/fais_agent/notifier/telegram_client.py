"""Raw Telegram Bot API access - a single HTTP call, no retry/error-suppression
logic here (that lives in service.py, same split as the downloader's fetcher.py).
"""

import requests

TELEGRAM_API_BASE = "https://api.telegram.org"
REQUEST_TIMEOUT_SECONDS = 15


def send_telegram_message(bot_token: str, chat_id: str, text: str) -> None:
    """Sends a plain-text message via the Telegram Bot API's sendMessage
    endpoint. Raises requests.RequestException on any network/HTTP failure -
    callers decide how to handle that (service.py catches it so a failed
    notification never crashes the daily report pipeline).
    """
    url = f"{TELEGRAM_API_BASE}/bot{bot_token}/sendMessage"
    response = requests.post(
        url,
        json={"chat_id": chat_id, "text": text},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
