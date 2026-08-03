from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Company,
    MediaFile,
    ManpowerEntry,
    MaterialTransaction,
    Project,
    ProjectUser,
    ProgressEntry,
    User,
    VoiceNote,
    WhatsAppMessage,
)
from app.services.media_storage import persist_inbound_media
from app.services.voice_transcription import is_voice_media_type, transcribe_voice_note
from app.services.whatsapp_media import resolve_provider_media_url


def save_inbound_media_if_possible(
    db: Session,
    user: User,
    message: WhatsAppMessage,
    normalized,
) -> dict[str, str] | None:
    if not normalized.media_type:
        return None
    if is_voice_media_type(normalized.media_type):
        return None

    projects = projects_available_to_user(db, user)
    if len(projects) == 0:
        return {
            "processing_status": "media_no_active_project",
            "detail": "Inbound media was received, but the user has no active project.",
            "reply_text": (
                "I received your image/proof, but I could not find an active project for your "
                "user. Please ask your company admin to assign you to a project."
            ),
        }

    if len(projects) > 1:
        return {
            "processing_status": "media_needs_project",
            "detail": "Inbound media was received, but project selection is required.",
            "reply_text": (
                "I received your image/proof, but I need to know which project it belongs to. "
                "Please reply with the project name or project code."
            ),
        }

    project = projects[0]
    link_target = _find_latest_linkable_entry(db, user, project, message)
    media_file = MediaFile(
        company_id=project.company_id,
        project_id=project.id,
        uploaded_by=user.id,
        source_whatsapp_message_id=message.id,
        linked_entity_type=link_target["entity_type"] if link_target else "whatsapp_message",
        linked_entity_id=link_target["entity_id"] if link_target else message.id,
        media_type=normalized.media_type,
        storage_url=media_storage_url(normalized),
        file_name=normalized.media_file_name,
        caption=normalized.media_caption or message.message_text,
        provider_media_id=normalized.provider_media_id,
        processing_status=media_processing_status(normalized),
        captured_at=message.received_at,
    )
    db.add(media_file)
    _mark_linked_entry_has_proof(link_target)
    link_text = (
        f" and linked it to the latest {link_target['label']} entry"
        if link_target
        else ""
    )
    return {
        "processing_status": "media_stored",
        "detail": "Inbound media was stored as a project media/proof record.",
        "reply_text": (
            f"Received and stored this {normalized.media_type} proof for {project.name}{link_text}."
        ),
    }


def save_pending_media_project_selection_reply(
    db: Session,
    user: User,
    message: WhatsAppMessage,
) -> dict[str, str] | None:
    if not message.message_text:
        return None

    pending_media_message = _find_latest_pending_media_message(db, user)
    if not pending_media_message:
        return None

    match_result = _match_project_from_text(db, user, message.message_text)
    if match_result["status"] == "no_match":
        return {
            "processing_status": "media_needs_project",
            "detail": "Media project selection reply did not match an active project.",
            "reply_text": (
                "I could not match that to one of your active projects. "
                "Please send the project name or project code for the image/proof."
            ),
        }

    if match_result["status"] == "ambiguous":
        return {
            "processing_status": "media_needs_project",
            "detail": "Media project selection reply matched more than one project.",
            "reply_text": (
                "I found more than one matching project. Please send the exact project code "
                "for the image/proof."
            ),
        }

    project = match_result["project"]
    media_file = _create_media_file_from_pending_message(
        db=db,
        user=user,
        pending_media_message=pending_media_message,
        project=project,
    )
    pending_media_message.processing_status = "media_stored"
    message.raw_provider_payload = {
        **(message.raw_provider_payload or {}),
        "_cognos_media_project_selection": {
            "pending_media_message_id": str(pending_media_message.id),
            "media_file_id": str(media_file.id),
            "project_id": str(project.id),
        },
    }
    return {
        "processing_status": "media_project_selected",
        "detail": "Media project selection received and image/proof stored.",
        "reply_text": (
            f"Received. I stored the image/proof for {project.name}"
            f"{_media_link_reply_suffix(media_file)}."
        ),
    }


def resolve_provider_media_if_possible(normalized, provider_account):
    if not normalized.media_type:
        return None

    resolution = resolve_provider_media_url(normalized, provider_account)
    if resolution.media_url:
        normalized.media_url = resolution.media_url
    if resolution.mime_type and not normalized.media_mime_type:
        normalized.media_mime_type = resolution.mime_type
    if resolution.download_headers:
        normalized.media_download_headers = resolution.download_headers
    return resolution


def persist_media_if_possible(normalized, company_id):
    if not normalized.media_type:
        return None

    result = persist_inbound_media(normalized, company_id=company_id)
    normalized.stored_media_url = result.storage_url
    normalized.stored_media_status = result.status
    normalized.stored_media_error = result.error_message
    if result.mime_type and not normalized.media_mime_type:
        normalized.media_mime_type = result.mime_type
    if result.file_name and not normalized.media_file_name:
        normalized.media_file_name = result.file_name
    return result


def capture_voice_note_if_possible(
    db: Session,
    user: User,
    message: WhatsAppMessage,
    normalized,
) -> dict | None:
    if not is_voice_media_type(normalized.media_type):
        return None

    company = db.get(Company, user.company_id)
    transcription = transcribe_voice_note(normalized, company)
    project = single_project_available_to_user(db, user)
    voice_note = VoiceNote(
        company_id=user.company_id,
        project_id=project.id if project else None,
        uploaded_by=user.id,
        source_whatsapp_message_id=message.id,
        storage_url=media_storage_url(normalized),
        file_name=normalized.media_file_name,
        provider_media_id=normalized.provider_media_id,
        mime_type=normalized.media_mime_type,
        transcription_status=transcription.status,
        transcription_provider=transcription.provider_name,
        transcript_text=transcription.transcript_text,
        transcript_language=transcription.language,
        error_message=transcription.error_message,
        captured_at=message.received_at,
    )
    db.add(voice_note)
    db.flush()

    audit_payload = {
        "voice_note_id": str(voice_note.id),
        "transcription_status": transcription.status,
        "transcription_provider": transcription.provider_name,
        "transcript_available": bool(transcription.transcript_text),
    }

    if transcription.transcript_text:
        return {
            "processing_status": "voice_transcribed",
            "detail": "Inbound voice note was stored, transcribed, and sent to the assistant workflow.",
            "transcript_text": transcription.transcript_text,
            "audit_payload": audit_payload,
        }

    return {
        "processing_status": f"voice_{transcription.status}",
        "detail": "Inbound voice note was stored, but no transcript was available.",
        "reply_text": _voice_transcription_unavailable_reply(transcription.status),
        "audit_payload": audit_payload,
    }


def raw_provider_payload(normalized, provider_media_resolution, stored_media_result) -> dict:
    if not normalized.media_type:
        return normalized.raw_payload

    payload = {
        **normalized.raw_payload,
        "_cognos_media": normalized_media_audit_payload(normalized),
    }
    if provider_media_resolution:
        payload["_cognos_provider_media_resolution"] = {
            **(provider_media_resolution.audit_payload or {}),
            "status": provider_media_resolution.status,
            "error_message": provider_media_resolution.error_message,
        }
    if stored_media_result:
        payload["_cognos_media_storage"] = {
            **(stored_media_result.audit_payload or {}),
            "status": stored_media_result.status,
            "error_message": stored_media_result.error_message,
        }
    return payload


def normalized_media_audit_payload(normalized) -> dict[str, str | None]:
    return {
        "media_type": normalized.media_type,
        "media_url": normalized.media_url if media_has_storable_url(normalized) else None,
        "media_url_status": "runtime_only" if normalized.media_download_headers else None,
        "stored_media_url": normalized.stored_media_url,
        "stored_media_status": normalized.stored_media_status,
        "stored_media_error": normalized.stored_media_error,
        "media_file_name": normalized.media_file_name,
        "provider_media_id": normalized.provider_media_id,
        "media_caption": normalized.media_caption,
        "media_mime_type": normalized.media_mime_type,
        "transcription_text": normalized.transcription_text,
    }


def media_storage_url(normalized) -> str:
    if normalized.stored_media_url:
        return normalized.stored_media_url
    if media_has_storable_url(normalized):
        return normalized.media_url
    return f"provider://{normalized.provider_name}/{normalized.provider_media_id or 'media'}"


def media_has_storable_url(normalized) -> bool:
    return bool(normalized.media_url and not normalized.media_download_headers)


def media_processing_status(normalized) -> str:
    if normalized.stored_media_url:
        return "stored"
    if media_has_storable_url(normalized):
        return "stored_external_url"
    if normalized.stored_media_status:
        return normalized.stored_media_status
    return "provider_reference"


def projects_available_to_user(db: Session, user: User) -> list[Project]:
    if user.role in {"owner", "admin", "company_admin"}:
        return list(
            db.scalars(
                select(Project)
                .where(Project.company_id == user.company_id)
                .where(Project.status == "active")
                .order_by(Project.created_at.desc())
            ).all()
        )

    return list(
        db.scalars(
            select(Project)
            .join(ProjectUser, ProjectUser.project_id == Project.id)
            .where(Project.company_id == user.company_id)
            .where(Project.status == "active")
            .where(ProjectUser.user_id == user.id)
            .order_by(Project.created_at.desc())
        ).all()
    )


def single_project_available_to_user(db: Session, user: User) -> Project | None:
    projects = projects_available_to_user(db, user)
    return projects[0] if len(projects) == 1 else None


def _find_latest_pending_media_message(db: Session, user: User) -> WhatsAppMessage | None:
    pending_messages = list(
        db.scalars(
            select(WhatsAppMessage)
            .where(WhatsAppMessage.company_id == user.company_id)
            .where(WhatsAppMessage.user_id == user.id)
            .where(WhatsAppMessage.direction == "inbound")
            .where(WhatsAppMessage.processing_status == "media_needs_project")
            .order_by(WhatsAppMessage.received_at.desc())
            .limit(10)
        ).all()
    )
    for pending_message in pending_messages:
        if (pending_message.raw_provider_payload or {}).get("_cognos_media"):
            return pending_message
    return None


def _create_media_file_from_pending_message(
    db: Session,
    user: User,
    pending_media_message: WhatsAppMessage,
    project: Project,
) -> MediaFile:
    media_payload = (pending_media_message.raw_provider_payload or {}).get("_cognos_media") or {}
    link_target = _find_latest_linkable_entry(db, user, project, pending_media_message)
    media_file = MediaFile(
        company_id=project.company_id,
        project_id=project.id,
        uploaded_by=user.id,
        source_whatsapp_message_id=pending_media_message.id,
        linked_entity_type=link_target["entity_type"] if link_target else "whatsapp_message",
        linked_entity_id=link_target["entity_id"] if link_target else pending_media_message.id,
        media_type=media_payload.get("media_type") or "image",
        storage_url=_media_storage_url_from_payload(
            pending_media_message.provider_name,
            media_payload,
        ),
        file_name=media_payload.get("media_file_name"),
        caption=media_payload.get("media_caption") or pending_media_message.message_text,
        provider_media_id=media_payload.get("provider_media_id"),
        processing_status="stored"
        if media_payload.get("stored_media_url") or media_payload.get("media_url")
        else "provider_reference",
        captured_at=pending_media_message.received_at,
    )
    db.add(media_file)
    _mark_linked_entry_has_proof(link_target)
    db.flush()
    return media_file


def _find_latest_linkable_entry(
    db: Session,
    user: User,
    project: Project,
    media_message: WhatsAppMessage,
) -> dict | None:
    if not media_message.received_at:
        return None

    cutoff = media_message.received_at - timedelta(minutes=30)
    candidates = [
        _latest_progress_entry(db, user, project, cutoff, media_message.received_at),
        _latest_manpower_entry(db, user, project, cutoff, media_message.received_at),
        _latest_material_transaction(db, user, project, cutoff, media_message.received_at),
    ]
    candidates = [candidate for candidate in candidates if candidate]
    if not candidates:
        return None
    return max(candidates, key=lambda candidate: candidate["created_at"])


def _latest_progress_entry(
    db: Session,
    user: User,
    project: Project,
    cutoff,
    received_at,
) -> dict | None:
    entry = db.scalar(
        select(ProgressEntry)
        .where(ProgressEntry.company_id == project.company_id)
        .where(ProgressEntry.project_id == project.id)
        .where(ProgressEntry.entered_by == user.id)
        .where(ProgressEntry.created_at >= cutoff)
        .where(ProgressEntry.created_at <= received_at)
        .order_by(ProgressEntry.created_at.desc())
    )
    if not entry:
        return None
    return {
        "entity": entry,
        "entity_type": "progress_entry",
        "entity_id": entry.id,
        "label": "progress",
        "created_at": entry.created_at,
    }


def _latest_manpower_entry(
    db: Session,
    user: User,
    project: Project,
    cutoff,
    received_at,
) -> dict | None:
    entry = db.scalar(
        select(ManpowerEntry)
        .where(ManpowerEntry.company_id == project.company_id)
        .where(ManpowerEntry.project_id == project.id)
        .where(ManpowerEntry.entered_by == user.id)
        .where(ManpowerEntry.created_at >= cutoff)
        .where(ManpowerEntry.created_at <= received_at)
        .order_by(ManpowerEntry.created_at.desc())
    )
    if not entry:
        return None
    return {
        "entity": entry,
        "entity_type": "manpower_entry",
        "entity_id": entry.id,
        "label": "manpower",
        "created_at": entry.created_at,
    }


def _latest_material_transaction(
    db: Session,
    user: User,
    project: Project,
    cutoff,
    received_at,
) -> dict | None:
    entry = db.scalar(
        select(MaterialTransaction)
        .where(MaterialTransaction.company_id == project.company_id)
        .where(MaterialTransaction.project_id == project.id)
        .where(MaterialTransaction.entered_by == user.id)
        .where(MaterialTransaction.created_at >= cutoff)
        .where(MaterialTransaction.created_at <= received_at)
        .order_by(MaterialTransaction.created_at.desc())
    )
    if not entry:
        return None
    return {
        "entity": entry,
        "entity_type": "material_transaction",
        "entity_id": entry.id,
        "label": "material",
        "created_at": entry.created_at,
    }


def _mark_linked_entry_has_proof(link_target: dict | None) -> None:
    if not link_target or link_target["entity_type"] != "material_transaction":
        return
    link_target["entity"].proof_status = "attached"


def _media_link_reply_suffix(media_file: MediaFile) -> str:
    labels = {
        "progress_entry": " and linked it to the latest progress entry",
        "manpower_entry": " and linked it to the latest manpower entry",
        "material_transaction": " and linked it to the latest material entry",
    }
    return labels.get(media_file.linked_entity_type or "", "")


def _media_storage_url_from_payload(provider_name: str, media_payload: dict) -> str:
    if media_payload.get("stored_media_url"):
        return media_payload["stored_media_url"]
    if media_payload.get("media_url"):
        return media_payload["media_url"]
    return f"provider://{provider_name}/{media_payload.get('provider_media_id') or 'media'}"


def _match_project_from_text(db: Session, user: User, project_selection_text: str) -> dict:
    text = _normalize_project_text(project_selection_text)
    if not text:
        return {"status": "no_match", "project": None}

    projects = projects_available_to_user(db, user)
    exact_matches = [
        project
        for project in projects
        if text in {_normalize_project_text(project.code), _normalize_project_text(project.name)}
    ]
    if len(exact_matches) == 1:
        return {"status": "matched", "project": exact_matches[0]}
    if len(exact_matches) > 1:
        return {"status": "ambiguous", "project": None}

    partial_matches = [
        project
        for project in projects
        if _project_text_matches(text, project.name) or _project_text_matches(text, project.code)
    ]
    if len(partial_matches) == 1:
        return {"status": "matched", "project": partial_matches[0]}
    if len(partial_matches) > 1:
        return {"status": "ambiguous", "project": None}

    return {"status": "no_match", "project": None}


def _project_text_matches(text: str, candidate: str | None) -> bool:
    candidate_text = _normalize_project_text(candidate)
    return bool(candidate_text and (text in candidate_text or candidate_text in text))


def _normalize_project_text(value: str | None) -> str:
    return " ".join((value or "").strip().lower().replace("-", " ").split())


def _voice_transcription_unavailable_reply(status: str) -> str:
    if status == "unsupported_format":
        return (
            "Received your voice note, but this audio format needs conversion before I can "
            "transcribe it. Please type the update for now so I can record it."
        )
    if status == "media_unavailable":
        return (
            "Received your voice note, but I only received the provider media reference, not a "
            "downloadable audio file. Please type the update for now so I can record it."
        )
    if status in {"platform_key_not_configured", "company_key_not_configured", "not_configured"}:
        return (
            "Received your voice note, but voice transcription is not configured yet. "
            "Please type the update for now, or ask your admin to enable voice transcription."
        )
    if status == "download_failed":
        return (
            "Received your voice note, but I could not download the audio for transcription. "
            "Please type the update for now so I can record it."
        )
    if status == "transcription_failed":
        return (
            "Received your voice note, but transcription failed. Please type the update for now "
            "so I can record it."
        )
    return (
        "Received your voice note. I have stored it for audit, but transcription is not ready yet. "
        "Please type the update for now so I can record it."
    )
