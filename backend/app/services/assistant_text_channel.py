from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AssistantConversationState,
    AssistantParseResult,
    MessagingIdentity,
    User,
    WhatsAppMessage,
    WhatsAppProviderAccount,
)
from app.services.assistant_parser import parse_message
from app.services.assistant_saver import (
    apply_activity_verification_reply,
    apply_missing_information_reply,
    apply_pending_confirmation_correction,
    apply_verified_activity_aliases,
    is_affirmative_confirmation,
    save_latest_confirmed_update,
    save_project_selection_reply,
)
from app.services.assistant_validation import apply_knowledgebase_validation
from app.services.assistant_workflow import build_conversation_decision
from app.services.media_capture_workflow import (
    capture_voice_note_if_possible,
    persist_media_if_possible,
    raw_provider_payload,
    resolve_provider_media_if_possible,
    save_inbound_media_if_possible,
    save_pending_media_project_selection_reply,
)
from app.services.whatsapp_provider import (
    NormalizedInboundMessage,
    find_provider_account_for_inbound,
    queue_outbound_text_message,
)


@dataclass(frozen=True)
class TextChannelProcessingResult:
    status: str
    message_id: UUID | None
    processing_status: str
    detail: str


def process_inbound_text_channel_message(
    *,
    db: Session,
    normalized: NormalizedInboundMessage,
    identity: MessagingIdentity | None = None,
) -> TextChannelProcessingResult:
    """Process an inbound non-media message through the shared assistant workflow."""
    provider_account = find_provider_account_for_inbound(
        db,
        normalized.provider_name,
        normalized.provider_account_id,
    )
    user = _resolve_user_from_identity(db, identity)
    company_id = (
        user.company_id
        if user
        else identity.company_id
        if identity
        else provider_account.company_id
        if provider_account
        else None
    )
    provider_media_resolution = resolve_provider_media_if_possible(
        normalized,
        provider_account,
    )
    stored_media_result = persist_media_if_possible(normalized, company_id)
    processing_status = "received" if user else "unknown_user"

    message = WhatsAppMessage(
        company_id=company_id,
        user_id=user.id if user else None,
        phone=normalized.phone,
        direction="inbound",
        message_text=normalized.message_text,
        provider_name=normalized.provider_name,
        provider_message_id=normalized.provider_message_id,
        provider_account_id=normalized.provider_account_id,
        raw_provider_payload=raw_provider_payload(
            normalized,
            provider_media_resolution,
            stored_media_result,
        ),
        processing_status=processing_status,
    )
    db.add(message)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = _find_existing_message(
            db,
            normalized.provider_name,
            normalized.provider_message_id,
        )
        if existing:
            return TextChannelProcessingResult(
                status="duplicate",
                message_id=existing.id,
                processing_status=existing.processing_status,
                detail="Provider message was already received.",
            )
        raise

    db.refresh(message)

    if not user:
        _queue_assistant_reply(
            db,
            message,
            _unknown_user_reply(message) if message.company_id else None,
            reason="unknown_user",
        )
        db.commit()
        db.refresh(message)
        return TextChannelProcessingResult(
            status="accepted",
            message_id=message.id,
            processing_status=message.processing_status,
            detail="Inbound message stored, but the Telegram identity is not linked to a user.",
        )

    voice_result = capture_voice_note_if_possible(db, user, message, normalized)
    if voice_result:
        message.raw_provider_payload = {
            **(message.raw_provider_payload or {}),
            "_cognos_voice": voice_result["audit_payload"],
        }
        if not voice_result.get("transcript_text"):
            return _finish_with_reply(
                db=db,
                message=message,
                processing_status=voice_result["processing_status"],
                reply_text=voice_result["reply_text"],
                reason="assistant_voice_capture",
                detail=voice_result["detail"],
            )
        message.message_text = voice_result["transcript_text"]

    if not normalized.media_type:
        media_project_result = save_pending_media_project_selection_reply(db, user, message)
        if media_project_result:
            return _finish_with_reply(
                db=db,
                message=message,
                processing_status=media_project_result["processing_status"],
                reply_text=media_project_result["reply_text"],
                reason="assistant_media_project_selection",
                detail=media_project_result["detail"],
            )

    media_result = save_inbound_media_if_possible(db, user, message, normalized)
    if media_result:
        return _finish_with_reply(
            db=db,
            message=message,
            processing_status=media_result["processing_status"],
            reply_text=media_result["reply_text"],
            reason="assistant_media_capture",
            detail=media_result["detail"],
        )

    if not message.message_text:
        return _finish_with_reply(
            db=db,
            message=message,
            processing_status="media_received",
            reply_text=(
                "I received the file, but I could not read a site update from it. "
                "Please type the details you want me to record."
            ),
            reason="assistant_media_no_text",
            detail="Inbound media message stored without text for assistant parsing.",
        )

    project_selection_result = save_project_selection_reply(
        db=db,
        user=user,
        project_selection_text=message.message_text,
    )
    if project_selection_result.handled:
        return _finish_with_reply(
            db=db,
            message=message,
            processing_status=project_selection_result.processing_status,
            reply_text=project_selection_result.reply_text,
            reason="assistant_project_selection",
            detail=project_selection_result.detail,
        )

    activity_verification_result = apply_activity_verification_reply(
        db=db,
        user=user,
        verification_text=message.message_text,
    )
    if activity_verification_result.handled:
        return _finish_with_reply(
            db=db,
            message=message,
            processing_status=activity_verification_result.processing_status,
            reply_text=activity_verification_result.reply_text,
            reason="assistant_activity_verification",
            detail=activity_verification_result.detail,
        )

    missing_information_result = apply_missing_information_reply(
        db=db,
        user=user,
        missing_information_text=message.message_text,
    )
    if missing_information_result.handled:
        return _finish_with_reply(
            db=db,
            message=message,
            processing_status=missing_information_result.processing_status,
            reply_text=missing_information_result.reply_text,
            reason="assistant_missing_information",
            detail=missing_information_result.detail,
        )

    correction_result = apply_pending_confirmation_correction(
        db=db,
        user=user,
        correction_message_text=message.message_text,
    )
    if correction_result.handled:
        return _finish_with_reply(
            db=db,
            message=message,
            processing_status=correction_result.processing_status,
            reply_text=correction_result.reply_text,
            reason="assistant_correction",
            detail=correction_result.detail,
        )

    if is_affirmative_confirmation(message.message_text):
        save_result = save_latest_confirmed_update(
            db=db,
            user=user,
            confirmation_message_text=message.message_text,
        )
        if save_result.handled:
            return _finish_with_reply(
                db=db,
                message=message,
                processing_status=save_result.processing_status,
                reply_text=save_result.reply_text,
                reason="assistant_confirmation",
                detail=save_result.detail,
            )

    parsed = apply_knowledgebase_validation(
        db,
        user,
        apply_verified_activity_aliases(db, user, parse_message(message.message_text)),
    )
    parse_result = AssistantParseResult(
        company_id=message.company_id,
        user_id=message.user_id,
        whatsapp_message_id=message.id,
        intent=parsed.intent,
        confidence=parsed.confidence,
        input_language=parsed.input_language,
        extracted_data=parsed.extracted_data,
        missing_fields=parsed.missing_fields,
        validation_status=parsed.validation_status,
        assistant_summary=parsed.assistant_summary,
        next_action=parsed.next_action,
    )
    db.add(parse_result)
    db.flush()

    decision = build_conversation_decision(parse_result, message.message_text)
    conversation_state = AssistantConversationState(
        company_id=message.company_id,
        user_id=message.user_id,
        whatsapp_message_id=message.id,
        parse_result_id=parse_result.id,
        status=decision.status,
        pending_intent=decision.pending_intent,
        pending_data=decision.pending_data,
        missing_fields=decision.missing_fields,
        confirmation_prompt=decision.confirmation_prompt,
        last_user_message=message.message_text,
    )
    db.add(conversation_state)
    message.processing_status = (
        decision.status if message.processing_status == "received" else message.processing_status
    )
    _queue_assistant_reply(
        db,
        message,
        decision.confirmation_prompt,
        reason="assistant_prompt",
    )
    db.commit()
    db.refresh(message)
    return TextChannelProcessingResult(
        status="accepted",
        message_id=message.id,
        processing_status=message.processing_status,
        detail="Inbound text message normalized, stored, and parsed.",
    )


def find_active_messaging_identity(
    db: Session,
    *,
    provider_name: str,
    provider_user_id: str | None,
    provider_chat_id: str | None,
) -> MessagingIdentity | None:
    normalized_provider = _normalize_provider_name(provider_name)
    query = (
        select(MessagingIdentity)
        .where(MessagingIdentity.provider_name == normalized_provider)
        .where(MessagingIdentity.status == "active")
    )
    criteria = []
    if provider_user_id:
        criteria.append(MessagingIdentity.provider_user_id == provider_user_id)
    if provider_chat_id:
        criteria.append(MessagingIdentity.provider_chat_id == provider_chat_id)
    if not criteria:
        return None
    return db.scalar(query.where(or_(*criteria)).order_by(MessagingIdentity.created_at.desc()))


def _finish_with_reply(
    *,
    db: Session,
    message: WhatsAppMessage,
    processing_status: str,
    reply_text: str | None,
    reason: str,
    detail: str,
) -> TextChannelProcessingResult:
    message.processing_status = processing_status
    _queue_assistant_reply(db, message, reply_text, reason=reason)
    db.commit()
    db.refresh(message)
    return TextChannelProcessingResult(
        status="accepted",
        message_id=message.id,
        processing_status=message.processing_status,
        detail=detail,
    )


def _queue_assistant_reply(
    db: Session,
    inbound_message: WhatsAppMessage,
    reply_text: str | None,
    *,
    reason: str,
) -> None:
    if not reply_text or not inbound_message.company_id or not inbound_message.phone:
        return

    queue_outbound_text_message(
        db=db,
        company_id=inbound_message.company_id,
        user_id=inbound_message.user_id,
        to_phone=inbound_message.phone,
        message_text=reply_text,
        provider_name=inbound_message.provider_name,
        provider_account_id=inbound_message.provider_account_id,
        reason=reason,
    )


def _resolve_user_from_identity(db: Session, identity: MessagingIdentity | None) -> User | None:
    if not identity:
        return None
    user = db.get(User, identity.user_id)
    if not user or not user.is_active or user.company_id != identity.company_id:
        return None
    return user


def _unknown_user_reply(message: WhatsAppMessage) -> str:
    if message.provider_name == "telegram":
        telegram_meta = (message.raw_provider_payload or {}).get("_cognos_telegram") or {}
        chat_id = telegram_meta.get("chat_id") or _telegram_chat_id_from_phone(message.phone)
        provider_user_id = telegram_meta.get("provider_user_id") or chat_id
        return (
            "This Telegram chat is not linked to a Cognos AI user yet.\n\n"
            "Please share these details with your company admin so they can map your chat in "
            "the Cognos AI dashboard:\n"
            f"Telegram user ID: {provider_user_id or '-'}\n"
            f"Telegram chat ID: {chat_id or '-'}"
        )

    return (
        "This chat is not linked to a Cognos AI user yet. "
        "Please ask your company admin to map your chat before sending site updates."
    )


def _telegram_chat_id_from_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    if phone.startswith("telegram:"):
        return phone.removeprefix("telegram:")
    return phone


def _find_existing_message(
    db: Session,
    provider_name: str,
    provider_message_id: str | None,
) -> WhatsAppMessage | None:
    if not provider_message_id:
        return None
    return db.scalar(
        select(WhatsAppMessage)
        .where(WhatsAppMessage.provider_name == provider_name)
        .where(WhatsAppMessage.provider_message_id == provider_message_id)
    )


def _normalize_provider_name(provider_name: str) -> str:
    return provider_name.strip().lower().replace("-", "_")
