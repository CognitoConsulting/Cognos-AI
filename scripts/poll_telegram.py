"""Poll Telegram Bot API and forward updates to the local Cognos AI backend.

This is intended for local/pilot testing before a public HTTPS webhook is available.

Required environment:

    TELEGRAM_BOT_TOKEN=123456:abc...

Optional environment:

    COGNOS_API_BASE=http://localhost:8000
    TELEGRAM_PROVIDER_ACCOUNT_ID=local-telegram-bot
"""

from __future__ import annotations

import json
import os
import sys
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


DEFAULT_API_BASE = "http://localhost:8000"
DEFAULT_PROVIDER_ACCOUNT_ID = "local-telegram-bot"


def main() -> int:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        print("TELEGRAM_BOT_TOKEN is required.", file=sys.stderr)
        return 1

    api_base = os.getenv("COGNOS_API_BASE", DEFAULT_API_BASE).rstrip("/")
    provider_account_id = os.getenv(
        "TELEGRAM_PROVIDER_ACCOUNT_ID",
        DEFAULT_PROVIDER_ACCOUNT_ID,
    )
    offset: int | None = None
    print(
        "Polling Telegram updates. Press Ctrl+C to stop. "
        f"Forwarding to {api_base}/webhooks/telegram/{provider_account_id}"
    )

    while True:
        try:
            updates = get_updates(token, offset=offset)
            for update in updates:
                update_id = update.get("update_id")
                if isinstance(update_id, int):
                    offset = update_id + 1
                forward_update(api_base, provider_account_id, update)
        except KeyboardInterrupt:
            print("\nStopped.")
            return 0
        except Exception as exc:  # noqa: BLE001 - local utility should keep polling.
            print(f"Polling error: {exc}", file=sys.stderr)
            sleep(5)


def get_updates(token: str, *, offset: int | None) -> list[dict]:
    params = {"timeout": 25, "allowed_updates": json.dumps(["message"])}
    if offset is not None:
        params["offset"] = offset
    url = f"https://api.telegram.org/bot{token}/getUpdates?{urlencode(params)}"
    with urlopen(url, timeout=35) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram getUpdates failed: {payload}")
    return list(payload.get("result") or [])


def forward_update(api_base: str, provider_account_id: str, update: dict) -> None:
    url = f"{api_base}/webhooks/telegram/{provider_account_id}"
    body = json.dumps(update).encode("utf-8")
    request = Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8")
        raise RuntimeError(f"Backend rejected update: {exc.code} {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not reach backend: {exc}") from exc

    print(
        f"Update {update.get('update_id')} -> "
        f"{result.get('processing_status')} ({result.get('detail')})"
    )


if __name__ == "__main__":
    raise SystemExit(main())
