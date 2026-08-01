from __future__ import annotations

from typing import Any

from app.services.whatsapp_provider import NormalizedInboundMessage


def normalize_telegram_payload(
    payload: dict[str, Any],
    *,
    provider_account_id: str | None = None,
) -> NormalizedInboundMessage | None:
    """Normalize Telegram Bot API webhook/test payloads into the assistant channel shape."""
    message = _telegram_message(payload)
    if not message:
        return _normalize_generic_telegram_payload(payload, provider_account_id=provider_account_id)

    chat = message.get("chat") if isinstance(message.get("chat"), dict) else {}
    sender = message.get("from") if isinstance(message.get("from"), dict) else {}
    chat_id = _first_text(chat.get("id"))
    sender_id = _first_text(sender.get("id"))
    text = _first_text(message.get("text"), message.get("caption"))
    message_id = _first_text(message.get("message_id"))
    update_id = _first_text(payload.get("update_id"))
    provider_message_id = ":".join(
        part for part in [update_id, message_id] if part
    ) or None

    if not text:
        return None

    raw_payload = {
        **payload,
        "_cognos_telegram": {
            "chat_id": chat_id,
            "provider_user_id": sender_id,
            "username": _first_text(sender.get("username")),
            "display_name": _telegram_display_name(sender),
        },
    }

    return NormalizedInboundMessage(
        provider_name="telegram",
        provider_message_id=provider_message_id,
        provider_account_id=provider_account_id or _first_text(payload.get("provider_account_id")),
        phone=_telegram_channel_address(chat_id),
        message_text=text,
        media_type=None,
        media_url=None,
        media_file_name=None,
        provider_media_id=None,
        media_caption=None,
        media_mime_type=None,
        media_download_headers=None,
        stored_media_url=None,
        stored_media_status=None,
        stored_media_error=None,
        transcription_text=None,
        raw_payload=raw_payload,
    )


def _normalize_generic_telegram_payload(
    payload: dict[str, Any],
    *,
    provider_account_id: str | None,
) -> NormalizedInboundMessage | None:
    chat_id = _first_text(
        payload.get("telegram_chat_id"),
        payload.get("chat_id"),
        payload.get("provider_chat_id"),
    )
    provider_user_id = _first_text(
        payload.get("telegram_user_id"),
        payload.get("user_id"),
        payload.get("provider_user_id"),
        chat_id,
    )
    text = _first_text(payload.get("message_text"), payload.get("text"), payload.get("body"))
    provider_message_id = _first_text(
        payload.get("provider_message_id"),
        payload.get("message_id"),
        payload.get("id"),
    )
    if not text:
        return None

    raw_payload = {
        **payload,
        "_cognos_telegram": {
            "chat_id": chat_id,
            "provider_user_id": provider_user_id,
            "username": _first_text(payload.get("username")),
            "display_name": _first_text(payload.get("display_name")),
        },
    }

    return NormalizedInboundMessage(
        provider_name="telegram",
        provider_message_id=provider_message_id,
        provider_account_id=provider_account_id or _first_text(payload.get("provider_account_id")),
        phone=_telegram_channel_address(chat_id),
        message_text=text,
        media_type=None,
        media_url=None,
        media_file_name=None,
        provider_media_id=None,
        media_caption=None,
        media_mime_type=None,
        media_download_headers=None,
        stored_media_url=None,
        stored_media_status=None,
        stored_media_error=None,
        transcription_text=None,
        raw_payload=raw_payload,
    )


def _telegram_message(payload: dict[str, Any]) -> dict[str, Any] | None:
    for key in ["message", "edited_message", "channel_post"]:
        value = payload.get(key)
        if isinstance(value, dict):
            return value
    return None


def _telegram_channel_address(chat_id: str | None) -> str | None:
    return f"telegram:{chat_id}" if chat_id else None


def _telegram_display_name(sender: dict[str, Any]) -> str | None:
    first_name = _first_text(sender.get("first_name"))
    last_name = _first_text(sender.get("last_name"))
    username = _first_text(sender.get("username"))
    full_name = " ".join(part for part in [first_name, last_name] if part)
    return full_name or username


def _first_text(*values: Any) -> str | None:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None
