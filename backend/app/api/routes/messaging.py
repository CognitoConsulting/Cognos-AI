from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    get_auth_context,
    get_database_session,
    require_company_admin_access,
)
from app.models import MessagingIdentity, User
from app.schemas.messaging import (
    MessagingIdentityCreate,
    MessagingIdentityRead,
    MessagingIdentityUpdate,
)
from app.schemas.whatsapp import WhatsAppWebhookAccepted
from app.services.assistant_text_channel import (
    find_active_messaging_identity,
    process_inbound_text_channel_message,
)
from app.services.telegram_provider import normalize_telegram_payload

router = APIRouter()


@router.post(
    "/companies/{company_id}/messaging-identities",
    response_model=MessagingIdentityRead,
    status_code=status.HTTP_201_CREATED,
)
def create_messaging_identity(
    company_id: UUID,
    payload: MessagingIdentityCreate,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> MessagingIdentity:
    require_company_admin_access(db, company_id, auth)
    _require_company_user(db, company_id, payload.user_id)
    identity = MessagingIdentity(
        company_id=company_id,
        user_id=payload.user_id,
        provider_name=_normalize_provider_name(payload.provider_name),
        provider_user_id=payload.provider_user_id.strip(),
        provider_chat_id=payload.provider_chat_id.strip(),
        display_name=payload.display_name,
        status=payload.status,
    )
    db.add(identity)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _conflict_error("Messaging identity already exists for this provider user/chat.") from exc
    db.refresh(identity)
    return identity


@router.get(
    "/companies/{company_id}/messaging-identities",
    response_model=list[MessagingIdentityRead],
)
def list_messaging_identities(
    company_id: UUID,
    provider_name: str | None = None,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> list[MessagingIdentity]:
    require_company_admin_access(db, company_id, auth)
    query = select(MessagingIdentity).where(MessagingIdentity.company_id == company_id)
    if provider_name:
        query = query.where(
            MessagingIdentity.provider_name == _normalize_provider_name(provider_name)
        )
    return list(db.scalars(query.order_by(MessagingIdentity.created_at.desc())).all())


@router.patch(
    "/companies/{company_id}/messaging-identities/{identity_id}",
    response_model=MessagingIdentityRead,
)
def update_messaging_identity(
    company_id: UUID,
    identity_id: UUID,
    payload: MessagingIdentityUpdate,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> MessagingIdentity:
    require_company_admin_access(db, company_id, auth)
    identity = db.get(MessagingIdentity, identity_id)
    if not identity or identity.company_id != company_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Messaging identity not found for this company.",
        )

    if payload.display_name is not None:
        identity.display_name = payload.display_name.strip() or None
    if payload.status is not None:
        identity.status = payload.status.strip().lower()
    identity.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(identity)
    return identity


@router.post(
    "/webhooks/telegram/{provider_account_id}",
    response_model=WhatsAppWebhookAccepted,
)
async def receive_telegram_webhook(
    provider_account_id: str,
    request: Request,
    db: Session = Depends(get_database_session),
) -> WhatsAppWebhookAccepted:
    payload = await request.json()
    normalized = normalize_telegram_payload(
        payload,
        provider_account_id=provider_account_id,
    )
    if not normalized:
        return WhatsAppWebhookAccepted(
            status="ignored",
            message_id=None,
            processing_status="ignored",
            detail="No inbound Telegram text, media, or voice message found in provider payload.",
        )

    telegram_meta = (normalized.raw_payload or {}).get("_cognos_telegram") or {}
    identity = find_active_messaging_identity(
        db,
        provider_name="telegram",
        provider_user_id=telegram_meta.get("provider_user_id"),
        provider_chat_id=telegram_meta.get("chat_id"),
    )
    result = process_inbound_text_channel_message(
        db=db,
        normalized=normalized,
        identity=identity,
    )
    return WhatsAppWebhookAccepted(
        status=result.status,
        message_id=result.message_id,
        processing_status=result.processing_status,
        detail=result.detail,
    )


def _require_company_user(db: Session, company_id: UUID, user_id: UUID) -> User:
    user = db.get(User, user_id)
    if not user or user.company_id != company_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found for this company.",
        )
    return user


def _conflict_error(detail: str):
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _normalize_provider_name(provider_name: str) -> str:
    return provider_name.strip().lower().replace("-", "_")
