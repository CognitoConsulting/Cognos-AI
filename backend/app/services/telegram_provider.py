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
    media = _telegram_media(message)
    provider_message_id = ":".join(
        part for part in [update_id, message_id] if part
    ) or None

    if not text and not media["media_type"]:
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
        media_type=media["media_type"],
        media_url=None,
        media_file_name=media["media_file_name"],
        provider_media_id=media["provider_media_id"],
        media_caption=media["media_caption"] or text,
        media_mime_type=media["media_mime_type"],
        media_download_headers=None,
        stored_media_url=None,
        stored_media_status=None,
        stored_media_error=None,
        transcription_text=media["transcription_text"],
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
    media_type = _normalize_media_type(
        _first_text(
            payload.get("media_type"),
            payload.get("type") if payload.get("type") in {"image", "photo", "video", "document", "audio", "voice"} else None,
        )
    )
    media_url = _first_text(
        payload.get("media_url"),
        payload.get("file_url"),
        payload.get("image_url"),
        payload.get("audio_url"),
        payload.get("voice_url"),
    )
    provider_media_id = _first_text(
        payload.get("provider_media_id"),
        payload.get("telegram_file_id"),
        payload.get("file_id"),
        payload.get("media_id"),
        payload.get("image_id"),
        payload.get("audio_id"),
        payload.get("voice_id"),
    )
    if not media_type and (media_url or provider_media_id):
        media_type = "image"
    provider_message_id = _first_text(
        payload.get("provider_message_id"),
        payload.get("message_id"),
        payload.get("id"),
    )
    if not text and not media_type:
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
        media_type=media_type,
        media_url=media_url,
        media_file_name=_first_text(payload.get("media_file_name"), payload.get("file_name")),
        provider_media_id=provider_media_id,
        media_caption=_first_text(payload.get("media_caption"), payload.get("caption")) or text,
        media_mime_type=_first_text(payload.get("media_mime_type"), payload.get("mime_type")),
        media_download_headers=None,
        stored_media_url=None,
        stored_media_status=None,
        stored_media_error=None,
        transcription_text=_first_text(
            payload.get("transcript"),
            payload.get("transcription"),
            payload.get("transcription_text"),
            payload.get("voice_transcript"),
        ),
        raw_payload=raw_payload,
    )


def _telegram_media(message: dict[str, Any]) -> dict[str, str | None]:
    photo_payload = _largest_photo(message.get("photo"))
    if photo_payload:
        return {
            "media_type": "image",
            "provider_media_id": _first_text(photo_payload.get("file_id")),
            "media_file_name": None,
            "media_caption": _first_text(message.get("caption")),
            "media_mime_type": None,
            "transcription_text": None,
        }

    for telegram_key, media_type in [
        ("voice", "voice"),
        ("audio", "audio"),
        ("document", "document"),
        ("video", "video"),
        ("animation", "video"),
        ("video_note", "video"),
    ]:
        media_payload = message.get(telegram_key)
        if not isinstance(media_payload, dict):
            continue
        return {
            "media_type": media_type,
            "provider_media_id": _first_text(media_payload.get("file_id")),
            "media_file_name": _first_text(media_payload.get("file_name")),
            "media_caption": _first_text(message.get("caption")),
            "media_mime_type": _first_text(media_payload.get("mime_type")),
            "transcription_text": _first_text(
                media_payload.get("transcript"),
                media_payload.get("transcription"),
                media_payload.get("transcription_text"),
            ),
        }

    return {
        "media_type": None,
        "provider_media_id": None,
        "media_file_name": None,
        "media_caption": None,
        "media_mime_type": None,
        "transcription_text": None,
    }


def _largest_photo(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, list):
        return None
    photos = [photo for photo in value if isinstance(photo, dict) and photo.get("file_id")]
    if not photos:
        return None
    return max(
        photos,
        key=lambda photo: int(photo.get("file_size") or photo.get("width") or 0),
    )


def _normalize_media_type(media_type: str | None) -> str | None:
    if not media_type:
        return None
    normalized = media_type.strip().lower().replace("-", "_")
    return "image" if normalized == "photo" else normalized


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
