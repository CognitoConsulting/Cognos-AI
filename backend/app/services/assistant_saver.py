from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Activity,
    ActivitySynonym,
    AssistantConversationState,
    ManpowerEntry,
    MaterialStockBalance,
    MaterialTransaction,
    ProgressEntry,
    Project,
    ProjectUser,
    User,
)
from app.services.assistant_parser import ParsedAssistantMessage
from app.services.construction_master import (
    MASTER_ACTIVITY_ALIASES,
    MASTER_UNIT_ALIASES,
    MASTER_UNIT_TERMS,
    merge_alias_maps,
    normalize_unit_alias,
)
from app.services.construction_quantity import (
    calculate_concrete_volume,
    calculation_to_extracted_data,
    extract_dimensions_m,
    extract_work_item_count,
    extract_work_item_type,
    format_calculation_summary,
)


AFFIRMATIVE_REPLIES = {
    "yes",
    "y",
    "ok",
    "okay",
    "save",
    "confirm",
    "confirmed",
    "haan",
    "ha",
    "han",
    "theek hai",
    "sahi hai",
}

NEGATIVE_REPLIES = {
    "no",
    "n",
    "nope",
    "nah",
    "nahi",
    "nahin",
    "galat",
}

CORRECTION_TERMS = {
    "change",
    "correct",
    "correction",
    "update",
    "replace",
    "actually",
    "instead",
    "galat",
    "sahi",
    "badal",
}

CORRECTION_FIELD_TERMS = {
    "qty",
    "quantity",
    "unit",
    "location",
    "area",
    "material",
    "activity",
    "trade",
    "worker",
    "workers",
    "dimension",
    "dimensions",
    "dims",
    "size",
    "footing",
    "footings",
    "column",
    "columns",
    "wall",
    "walls",
    "beam",
    "beams",
    "slab",
    "slabs",
    "mason",
    "helper",
    "labour",
    "labor",
    "mazdoor",
    "mistri",
    "electrician",
    "plumber",
    "carpenter",
    "painter",
}

UNIT_TERMS = {
    "sqm",
    "sqft",
    "cum",
    "bags",
    "bag",
    "kg",
    "ton",
    "tons",
    "nos",
    "pieces",
}

UNIT_TERMS = UNIT_TERMS | MASTER_UNIT_TERMS

UNIT_ALIASES = {
    "bag": {"bag"},
    "bags": {"bags"},
    "cum": {"cum", "cubic meter", "cubic meters", "cubic metre", "cubic metres"},
    "kg": {"kg", "kgs", "kilogram", "kilograms"},
    "nos": {"no", "nos", "number", "numbers"},
    "pieces": {"piece", "pieces", "pcs"},
    "sqft": {"sqft", "sq ft", "square feet", "square foot"},
    "sqm": {"sqm", "sq m", "square meter", "square meters", "square metre", "square metres"},
    "ton": {"ton"},
    "tons": {"tons"},
}

UNIT_ALIASES = merge_alias_maps(MASTER_UNIT_ALIASES, UNIT_ALIASES)

MATERIAL_TERMS = {
    "cement",
    "steel",
    "tmt",
    "rebar",
    "saria",
    "brick",
    "bricks",
    "sand",
    "aggregate",
    "tiles",
    "paint",
}

ACTIVITY_TERMS = {
    "bar bending",
    "blockwork",
    "block work",
    "plastering",
    "plaster",
    "brickwork",
    "brick work",
    "waterproofing",
    "water proofing",
    "painting",
    "tiling",
    "excavation",
    "concreting",
    "concrete pour",
    "concrete pouring",
    "rcc",
    "rcc work",
    "shuttering",
    "formwork",
    "form work",
    "slab casting",
    "slab",
    "footing casting",
    "column casting",
    "wall casting",
    "beam casting",
    "steel fixing",
}

ACTIVITY_TERMS = ACTIVITY_TERMS | {
    alias for aliases in MASTER_ACTIVITY_ALIASES.values() for alias in aliases
}

TRADE_TERMS = {
    "mason",
    "helper",
    "labour",
    "labor",
    "mazdoor",
    "mistri",
    "electrician",
    "plumber",
    "carpenter",
    "painter",
}


@dataclass(frozen=True)
class ConfirmationSaveResult:
    handled: bool
    processing_status: str
    detail: str
    saved_record_type: str | None = None
    saved_record_count: int = 0
    reply_text: str | None = None


def is_affirmative_confirmation(message_text: str | None) -> bool:
    normalized = (message_text or "").strip().lower().strip(".! ")
    return normalized in AFFIRMATIVE_REPLIES


def apply_verified_activity_aliases(
    db: Session,
    user: User,
    parsed_message: ParsedAssistantMessage,
) -> ParsedAssistantMessage:
    """Apply company-specific verified activity terms before asking the user again."""
    if parsed_message.intent != "progress":
        return parsed_message
    if "activity" not in (parsed_message.missing_fields or []):
        return parsed_message

    original_text = (parsed_message.extracted_data or {}).get("original_text")
    matched_activity = _find_matching_verified_activity(db, user, original_text)
    if not matched_activity:
        return parsed_message

    activity, matched_term = matched_activity
    extracted_data = dict(parsed_message.extracted_data or {})
    extracted_data["activity"] = activity.name
    extracted_data["activity_id"] = str(activity.id)
    extracted_data["verified_activity_term"] = matched_term
    parsed_message.extracted_data = extracted_data
    parsed_message.missing_fields = [
        field for field in parsed_message.missing_fields if field != "activity"
    ]
    parsed_message.confidence = "medium" if parsed_message.missing_fields else "high"
    parsed_message.validation_status = (
        "missing_information" if parsed_message.missing_fields else "needs_confirmation"
    )
    parsed_message.next_action = (
        "ask_missing_information" if parsed_message.missing_fields else "ask_confirmation"
    )
    parsed_message.assistant_summary = _build_progress_parse_summary(
        extracted_data,
        parsed_message.missing_fields,
    )
    return parsed_message


def apply_activity_verification_reply(
    db: Session,
    user: User,
    verification_text: str | None,
) -> ConfirmationSaveResult:
    pending_state = _find_latest_activity_verification_state(db, user)
    if not pending_state:
        return ConfirmationSaveResult(
            handled=False,
            processing_status="no_pending_activity_verification",
            detail="No pending assistant activity verification request was found for this user.",
        )

    pending_data = dict(pending_state.pending_data or {})
    activity_candidate = pending_data.get("activity_candidate")
    normalized_reply = _normalize_reply(verification_text)
    pending_state.last_user_message = verification_text
    pending_state.updated_at = datetime.utcnow()

    if normalized_reply in NEGATIVE_REPLIES:
        pending_state.confirmation_prompt = (
            "No problem. Please send the correct activity name I should record for this "
            "progress update."
        )
        db.commit()
        return ConfirmationSaveResult(
            handled=True,
            processing_status="awaiting_activity_verification",
            detail="Activity candidate was rejected; waiting for corrected activity name.",
            reply_text=pending_state.confirmation_prompt,
        )

    verified_activity_name = (
        activity_candidate
        if is_affirmative_confirmation(verification_text)
        else _extract_verified_activity_name(verification_text)
    )
    if not verified_activity_name:
        pending_state.confirmation_prompt = (
            "Please confirm the activity name. You can reply Yes to use "
            f"\"{activity_candidate}\", or send the correct activity name."
        )
        db.commit()
        return ConfirmationSaveResult(
            handled=True,
            processing_status="awaiting_activity_verification",
            detail="Activity verification reply did not contain a usable activity name.",
            reply_text=pending_state.confirmation_prompt,
        )

    activity = _get_or_create_company_activity(
        db=db,
        user=user,
        activity_name=verified_activity_name,
    )
    if activity_candidate:
        _get_or_create_activity_synonym(
            db=db,
            user=user,
            activity=activity,
            synonym=activity_candidate,
        )
    if verified_activity_name != activity_candidate:
        _get_or_create_activity_synonym(
            db=db,
            user=user,
            activity=activity,
            synonym=verified_activity_name,
        )

    pending_data["activity"] = activity.name
    pending_data["activity_id"] = str(activity.id)
    pending_data["verified_activity_term"] = activity_candidate or activity.name
    pending_state.pending_data = pending_data

    remaining_missing = [
        field
        for field in _remaining_missing_fields(pending_state.pending_intent, pending_data)
        if field != "activity"
    ]
    pending_state.missing_fields = remaining_missing

    if remaining_missing:
        pending_state.status = "awaiting_missing_information"
        pending_state.confirmation_prompt = _build_activity_verified_missing_information_prompt(
            activity.name,
            pending_state.pending_intent,
            remaining_missing,
        )
        db.commit()
        return ConfirmationSaveResult(
            handled=True,
            processing_status="awaiting_missing_information",
            detail="Activity term was verified, but more fields are still required.",
            reply_text=pending_state.confirmation_prompt,
        )

    pending_state.status = "awaiting_confirmation"
    pending_state.confirmation_prompt = _build_activity_verified_confirmation_prompt(
        activity.name,
        pending_state.pending_intent,
        pending_data,
    )
    db.commit()
    return ConfirmationSaveResult(
        handled=True,
        processing_status="awaiting_confirmation_completed",
        detail="Activity term was verified and the pending entry is ready for confirmation.",
        reply_text=pending_state.confirmation_prompt,
    )


def apply_pending_confirmation_correction(
    db: Session,
    user: User,
    correction_message_text: str | None,
) -> ConfirmationSaveResult:
    pending_state = _find_latest_pending_confirmation(db, user)
    if not pending_state:
        return ConfirmationSaveResult(
            handled=False,
            processing_status="no_pending_confirmation",
            detail="No pending assistant confirmation was found for this user.",
        )

    correction = _extract_correction(
        pending_state.pending_intent,
        pending_state.pending_data or {},
        correction_message_text,
    )
    if not correction:
        return ConfirmationSaveResult(
            handled=False,
            processing_status="no_correction_detected",
            detail="No correction fields were detected in this reply.",
        )

    pending_data = dict(pending_state.pending_data or {})
    pending_data.update(correction)
    pending_state.pending_data = pending_data
    pending_state.last_user_message = correction_message_text
    pending_state.confirmation_prompt = _build_corrected_confirmation_prompt(
        pending_state.pending_intent,
        pending_data,
    )
    pending_state.updated_at = datetime.utcnow()
    db.commit()

    return ConfirmationSaveResult(
        handled=True,
        processing_status="awaiting_confirmation_corrected",
        detail="Assistant confirmation was corrected and is waiting for confirmation again.",
        reply_text=pending_state.confirmation_prompt,
    )


def apply_missing_information_reply(
    db: Session,
    user: User,
    missing_information_text: str | None,
) -> ConfirmationSaveResult:
    pending_state = _find_latest_missing_information_state(db, user)
    if not pending_state:
        return ConfirmationSaveResult(
            handled=False,
            processing_status="no_pending_missing_information",
            detail="No pending assistant missing-information request was found for this user.",
        )

    if pending_state.pending_intent not in {
        "progress",
        "manpower",
        "material_received",
        "material_issued",
    }:
        return ConfirmationSaveResult(
            handled=False,
            processing_status="unsupported_missing_information_intent",
            detail="Pending missing-information state is not an actionable reporting intent.",
        )

    pending_data = dict(pending_state.pending_data or {})
    supplied_data = _extract_missing_information(
        pending_state.pending_intent,
        pending_state.missing_fields or [],
        missing_information_text,
        pending_data,
    )
    pending_state.last_user_message = missing_information_text
    pending_state.updated_at = datetime.utcnow()

    if supplied_data:
        pending_data.update(supplied_data)
        pending_state.pending_data = pending_data

    remaining_missing = _remaining_missing_fields(pending_state.pending_intent, pending_data)
    pending_state.missing_fields = remaining_missing

    if remaining_missing:
        pending_state.status = "awaiting_missing_information"
        pending_state.confirmation_prompt = _build_missing_information_followup_prompt(
            pending_state.pending_intent,
            remaining_missing,
            understood=supplied_data,
        )
        db.commit()
        return ConfirmationSaveResult(
            handled=True,
            processing_status="awaiting_missing_information",
            detail="Assistant missing-information reply was processed, but more fields are still required.",
            reply_text=pending_state.confirmation_prompt,
        )

    pending_state.status = "awaiting_confirmation"
    pending_state.confirmation_prompt = _build_completed_missing_information_prompt(
        pending_state.pending_intent,
        pending_data,
    )
    db.commit()
    return ConfirmationSaveResult(
        handled=True,
        processing_status="awaiting_confirmation_completed",
        detail="Assistant missing-information reply completed the pending entry.",
        reply_text=pending_state.confirmation_prompt,
    )


def save_latest_confirmed_update(
    db: Session,
    user: User,
    confirmation_message_text: str | None,
) -> ConfirmationSaveResult:
    pending_state = _find_latest_pending_confirmation(db, user)
    if not pending_state:
        return ConfirmationSaveResult(
            handled=False,
            processing_status="no_pending_confirmation",
            detail="No pending assistant confirmation was found for this user.",
        )

    project = _resolve_single_project_for_user(db, user)
    pending_state.last_user_message = confirmation_message_text
    pending_state.updated_at = datetime.utcnow()

    if not project:
        pending_state.status = "awaiting_project_selection"
        pending_state.missing_fields = ["project"]
        pending_state.confirmation_prompt = _build_project_selection_prompt(db, user)
        db.commit()
        return ConfirmationSaveResult(
            handled=True,
            processing_status="awaiting_project_selection",
            detail="Confirmation received, but project selection is required before saving.",
            reply_text=pending_state.confirmation_prompt,
        )

    return _save_pending_state_to_project(db, user, pending_state, project)


def save_project_selection_reply(
    db: Session,
    user: User,
    project_selection_text: str | None,
) -> ConfirmationSaveResult:
    pending_state = _find_latest_project_selection_state(db, user)
    if not pending_state:
        return ConfirmationSaveResult(
            handled=False,
            processing_status="no_pending_project_selection",
            detail="No pending project selection was found for this user.",
        )

    pending_state.last_user_message = project_selection_text
    pending_state.updated_at = datetime.utcnow()

    match_result = _match_project_from_text(db, user, project_selection_text)
    if match_result.status == "no_match":
        pending_state.confirmation_prompt = (
            "I could not match that to one of your active projects. "
            "Please send the project name or project code."
        )
        db.commit()
        return ConfirmationSaveResult(
            handled=True,
            processing_status="awaiting_project_selection",
            detail="Project selection was not recognized.",
            reply_text=pending_state.confirmation_prompt,
        )

    if match_result.status == "ambiguous":
        pending_state.confirmation_prompt = (
            "I found more than one matching project. Please send the exact project code."
        )
        db.commit()
        return ConfirmationSaveResult(
            handled=True,
            processing_status="awaiting_project_selection",
            detail="Project selection matched more than one project.",
            reply_text=pending_state.confirmation_prompt,
        )

    return _save_pending_state_to_project(db, user, pending_state, match_result.project)


def _save_pending_state_to_project(
    db: Session,
    user: User,
    pending_state: AssistantConversationState,
    project: Project,
) -> ConfirmationSaveResult:
    if not _user_can_save_intent(db, user, project, pending_state.pending_intent):
        pending_state.status = "permission_denied"
        pending_state.confirmation_prompt = (
            "I understood the update, but your current project role does not allow you to save "
            "this type of entry. Please ask your project manager or company admin to update "
            "your access."
        )
        db.commit()
        return ConfirmationSaveResult(
            handled=True,
            processing_status="permission_denied",
            detail="Confirmation received, but the user is not allowed to save this type of update.",
            reply_text=pending_state.confirmation_prompt,
        )

    record_count = _save_state_to_reporting_records(db, pending_state, project)
    pending_state.status = "saved"
    pending_state.missing_fields = []
    pending_state.confirmation_prompt = "Saved. I have recorded this site update."
    pending_state.updated_at = datetime.utcnow()
    db.commit()

    return ConfirmationSaveResult(
        handled=True,
        processing_status=f"saved_{pending_state.pending_intent}",
        detail="Confirmation received and update saved.",
        saved_record_type=pending_state.pending_intent,
        saved_record_count=record_count,
        reply_text=pending_state.confirmation_prompt,
    )


def _find_latest_pending_confirmation(
    db: Session,
    user: User,
) -> AssistantConversationState | None:
    return db.scalar(
        select(AssistantConversationState)
        .where(AssistantConversationState.company_id == user.company_id)
        .where(AssistantConversationState.user_id == user.id)
        .where(AssistantConversationState.status == "awaiting_confirmation")
        .order_by(AssistantConversationState.created_at.desc())
    )


def _find_latest_project_selection_state(
    db: Session,
    user: User,
) -> AssistantConversationState | None:
    return db.scalar(
        select(AssistantConversationState)
        .where(AssistantConversationState.company_id == user.company_id)
        .where(AssistantConversationState.user_id == user.id)
        .where(AssistantConversationState.status == "awaiting_project_selection")
        .order_by(AssistantConversationState.updated_at.desc())
    )


def _find_latest_missing_information_state(
    db: Session,
    user: User,
) -> AssistantConversationState | None:
    return db.scalar(
        select(AssistantConversationState)
        .where(AssistantConversationState.company_id == user.company_id)
        .where(AssistantConversationState.user_id == user.id)
        .where(AssistantConversationState.status == "awaiting_missing_information")
        .order_by(AssistantConversationState.updated_at.desc())
    )


def _find_latest_activity_verification_state(
    db: Session,
    user: User,
) -> AssistantConversationState | None:
    return db.scalar(
        select(AssistantConversationState)
        .where(AssistantConversationState.company_id == user.company_id)
        .where(AssistantConversationState.user_id == user.id)
        .where(AssistantConversationState.status == "awaiting_activity_verification")
        .order_by(AssistantConversationState.updated_at.desc())
    )


def _find_matching_verified_activity(
    db: Session,
    user: User,
    message_text: str | None,
) -> tuple[Activity, str] | None:
    normalized_message = _normalize_activity_phrase(message_text)
    if not normalized_message or not user.company_id:
        return None

    candidates: list[tuple[Activity, str]] = []
    activities = list(
        db.scalars(
            select(Activity)
            .where(Activity.company_id == user.company_id)
            .order_by(Activity.name.desc())
        ).all()
    )
    candidates.extend((activity, activity.name) for activity in activities)

    synonym_rows = db.execute(
        select(Activity, ActivitySynonym.synonym)
        .join(ActivitySynonym, ActivitySynonym.activity_id == Activity.id)
        .where(Activity.company_id == user.company_id)
    ).all()
    candidates.extend((activity, synonym) for activity, synonym in synonym_rows)

    matches = [
        (activity, term)
        for activity, term in candidates
        if _phrase_in_text(_normalize_activity_phrase(term), normalized_message)
    ]
    if not matches:
        return None
    return max(matches, key=lambda match: len(_normalize_activity_phrase(match[1])))


def _get_or_create_company_activity(
    *,
    db: Session,
    user: User,
    activity_name: str,
) -> Activity:
    normalized_name = _normalize_activity_phrase(activity_name)
    activity = next(
        (
            existing
            for existing in db.scalars(
                select(Activity).where(Activity.company_id == user.company_id)
            ).all()
            if _normalize_activity_phrase(existing.name) == normalized_name
        ),
        None,
    )
    if activity:
        return activity

    activity = Activity(
        company_id=user.company_id,
        name=_title_activity_name(activity_name),
        category="user_verified",
    )
    db.add(activity)
    db.flush()
    return activity


def _get_or_create_activity_synonym(
    *,
    db: Session,
    user: User,
    activity: Activity,
    synonym: str,
) -> ActivitySynonym | None:
    normalized_synonym = _normalize_activity_phrase(synonym)
    if not normalized_synonym:
        return None

    existing_synonym = next(
        (
            existing
            for existing in db.scalars(
                select(ActivitySynonym)
                .where(ActivitySynonym.company_id == user.company_id)
                .where(ActivitySynonym.activity_id == activity.id)
            ).all()
            if _normalize_activity_phrase(existing.synonym) == normalized_synonym
        ),
        None,
    )
    if existing_synonym:
        return existing_synonym

    activity_synonym = ActivitySynonym(
        company_id=user.company_id,
        activity_id=activity.id,
        synonym=synonym.strip(),
        language=None,
    )
    db.add(activity_synonym)
    db.flush()
    return activity_synonym


def _extract_verified_activity_name(verification_text: str | None) -> str | None:
    text = (verification_text or "").strip()
    if not text:
        return None
    named_value = _extract_named_value(text, ["activity", "work", "kaam"])
    if named_value:
        return named_value

    cleaned = re.sub(
        r"\b(?:record|use|activity|work|kaam|as|is|it is|should be|correct|name)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = " ".join(cleaned.strip(" .,!-_:").split())
    if _normalize_activity_phrase(cleaned) in AFFIRMATIVE_REPLIES | NEGATIVE_REPLIES:
        return None
    return cleaned or None


def _normalize_reply(value: str | None) -> str:
    return " ".join((value or "").strip().lower().strip(".! ").split())


def _normalize_activity_phrase(value: str | None) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", (value or "").lower())
    return " ".join(normalized.split())


def _phrase_in_text(normalized_phrase: str, normalized_text: str) -> bool:
    if not normalized_phrase:
        return False
    return bool(re.search(rf"(?<!\w){re.escape(normalized_phrase)}(?!\w)", normalized_text))


def _title_activity_name(activity_name: str) -> str:
    normalized = " ".join(activity_name.strip().split())
    small_words = {"and", "for", "in", "of", "to"}
    return " ".join(
        word if word.lower() in small_words else word.capitalize()
        for word in normalized.split()
    )


def _extract_missing_information(
    intent: str,
    missing_fields: list[str],
    message_text: str | None,
    pending_data: dict | None = None,
) -> dict:
    text = (message_text or "").strip()
    lowered = text.lower()
    if not text:
        return {}

    pending_data = pending_data or {}
    supplied: dict = {}
    quantity, unit = _extract_quantity_and_unit(lowered)
    if "quantity" in missing_fields and quantity is not None:
        supplied["quantity"] = quantity
    if "unit" in missing_fields:
        if unit:
            supplied["unit"] = unit
        else:
            unit_only = _extract_unit_only(lowered)
            if unit_only:
                supplied["unit"] = unit_only

    if intent == "progress":
        work_item_type = extract_work_item_type(lowered)
        if work_item_type:
            supplied["work_item_type"] = work_item_type
            count = extract_work_item_count(lowered, work_item_type)
            if count is not None:
                supplied["work_item_count"] = float(count)
                if "quantity" in missing_fields and "quantity" not in supplied:
                    supplied["quantity"] = float(count)
                if not supplied.get("unit"):
                    supplied["unit"] = "nos"

        dimensions_m = extract_dimensions_m(text)
        if "dimensions" in missing_fields and dimensions_m:
            supplied["dimensions_m"] = {key: float(value) for key, value in dimensions_m.items()}

    if "location" in missing_fields:
        location = _extract_named_value(text, ["location", "area", "site"])
        if not location:
            location = _extract_location(text)
        if not location and len(text.split()) <= 6 and not quantity:
            location = text
        if location:
            supplied["location"] = location

    if "activity" in missing_fields and intent == "progress":
        activity = _extract_named_value(text, ["activity", "work", "kaam"])
        if not activity:
            activity = _extract_activity_term(lowered)
        if activity:
            supplied["activity"] = activity

    if "material" in missing_fields and intent in {"material_received", "material_issued"}:
        material = _extract_named_value(text, ["material"])
        if not material:
            material = _extract_material_term(lowered)
        if material:
            supplied["material"] = material

    if "trade_counts" in missing_fields and intent == "manpower":
        trade_counts = _extract_trade_counts(lowered)
        if trade_counts:
            supplied["trade_counts"] = trade_counts

    if intent == "progress":
        supplied = _with_progress_calculation({**pending_data, **supplied}, supplied)

    return supplied


def _remaining_missing_fields(intent: str, pending_data: dict) -> list[str]:
    required_fields_by_intent = {
        "progress": ["activity", "quantity", "unit", "location"],
        "manpower": ["trade_counts", "location"],
        "material_received": ["material", "quantity", "unit"],
        "material_issued": ["material", "quantity", "unit"],
    }
    required_fields = list(required_fields_by_intent.get(intent, []))
    if intent == "progress" and _progress_requires_dimensions(pending_data):
        required_fields.append("dimensions")

    remaining = []
    for field in required_fields:
        value = (
            pending_data.get("calculated_quantity") or pending_data.get("dimensions_m")
            if field == "dimensions"
            else pending_data.get(field)
        )
        if value in [None, "", {}, []]:
            remaining.append(field)
    return remaining


def _progress_requires_dimensions(pending_data: dict) -> bool:
    return bool(
        pending_data.get("work_item_type")
        and pending_data.get("work_item_count") is not None
        and pending_data.get("unit") == "nos"
        and not pending_data.get("calculated_quantity")
    )


def _with_progress_calculation(pending_data: dict, supplied_data: dict) -> dict:
    work_item_type = pending_data.get("work_item_type")
    work_item_count = pending_data.get("work_item_count")
    dimensions_m = pending_data.get("dimensions_m")
    calculation = calculate_concrete_volume(
        work_item_type=work_item_type,
        work_item_count=work_item_count,
        dimensions_m=dimensions_m,
    )
    if not calculation:
        return supplied_data
    supplied_data.update(calculation_to_extracted_data(calculation))
    return supplied_data


def _extract_correction(
    intent: str,
    pending_data: dict,
    message_text: str | None,
) -> dict | None:
    text = (message_text or "").strip()
    lowered = text.lower()
    if not text or not _looks_like_correction(lowered):
        return None

    correction: dict = {}
    quantity, unit = _extract_quantity_and_unit(lowered)
    if intent in {"progress", "material_received", "material_issued"}:
        if quantity is not None:
            correction["quantity"] = quantity
        if unit:
            correction["unit"] = unit
        else:
            unit_only = _extract_unit_only(lowered)
            if unit_only:
                correction["unit"] = unit_only

    if intent in {"progress", "material_received", "material_issued"}:
        activity = _extract_named_value(text, ["activity", "work", "kaam"])
        material = _extract_named_value(text, ["material"])
        if activity and intent == "progress":
            correction["activity"] = activity
        if material and intent in {"material_received", "material_issued"}:
            correction["material"] = material

    location = _extract_named_value(text, ["location", "area", "site"])
    if not location:
        location = _extract_location(text)
    if location:
        correction["location"] = location

    if intent == "progress":
        work_item_type = extract_work_item_type(lowered)
        if work_item_type:
            correction["work_item_type"] = work_item_type
            count = extract_work_item_count(lowered, work_item_type)
            if count is not None:
                correction["work_item_count"] = float(count)
                correction["quantity"] = float(count)
                correction["unit"] = "nos"

        dimensions_m = extract_dimensions_m(text)
        if dimensions_m:
            correction["dimensions_m"] = {key: float(value) for key, value in dimensions_m.items()}

        correction = _with_progress_calculation({**pending_data, **correction}, correction)

    if intent == "manpower":
        trade_counts = _extract_trade_counts(lowered)
        if trade_counts:
            existing_counts = dict(pending_data.get("trade_counts") or {})
            existing_counts.update(trade_counts)
            correction["trade_counts"] = existing_counts

    if not correction:
        return None
    return correction


def _looks_like_correction(lowered: str) -> bool:
    if any(term in lowered for term in CORRECTION_TERMS):
        return True
    if any(term in lowered for term in CORRECTION_FIELD_TERMS):
        return True
    quantity, unit = _extract_quantity_and_unit(lowered)
    return bool(quantity is not None and unit and len(lowered.split()) <= 4)


def _extract_quantity_and_unit(lowered: str) -> tuple[float | None, str | None]:
    unit_pattern = "|".join(sorted(UNIT_TERMS, key=len, reverse=True))
    quantity_with_unit = re.search(rf"\b(\d+(?:\.\d+)?)\s*({unit_pattern})\b", lowered)
    if quantity_with_unit:
        return float(quantity_with_unit.group(1)), normalize_unit_alias(quantity_with_unit.group(2))

    quantity_with_unit_alias = _extract_quantity_with_unit_alias(lowered)
    if quantity_with_unit_alias:
        return quantity_with_unit_alias

    quantity = re.search(
        r"\b(?:qty|quantity|change quantity to|quantity to|make it|actually)\s*(?:is|to|=)?\s*(\d+(?:\.\d+)?)\b",
        lowered,
    )
    unit = re.search(rf"\b(?:unit|in)\s*(?:is|to|=)?\s*({unit_pattern})\b", lowered)
    if quantity:
        return float(quantity.group(1)), normalize_unit_alias(unit.group(1)) if unit else None

    loose_number = re.search(r"\b(\d+(?:\.\d+)?)\b", lowered)
    return (
        (float(loose_number.group(1)), normalize_unit_alias(unit.group(1)) if unit else None)
        if loose_number
        else (None, None)
    )


def _extract_unit_only(lowered: str) -> str | None:
    unit_pattern = "|".join(sorted(UNIT_TERMS, key=len, reverse=True))
    match = re.search(rf"\b(?:unit|in)\s*(?:is|to|=)?\s*({unit_pattern})\b", lowered)
    if match:
        return normalize_unit_alias(match.group(1))

    alias = _extract_unit_alias(lowered)
    if alias:
        return alias

    direct_match = re.search(rf"^\s*({unit_pattern})\s*[.!]?\s*$", lowered)
    return normalize_unit_alias(direct_match.group(1)) if direct_match else None


def _extract_quantity_with_unit_alias(lowered: str) -> tuple[float, str] | None:
    quantity = re.search(r"\b(\d+(?:\.\d+)?)\b", lowered)
    if not quantity:
        return None

    unit = _extract_unit_alias(lowered)
    if not unit:
        return None

    return float(quantity.group(1)), unit


def _extract_unit_alias(lowered: str) -> str | None:
    for canonical, aliases in UNIT_ALIASES.items():
        for alias in sorted(aliases, key=len, reverse=True):
            if re.search(rf"\b{re.escape(alias)}\b", lowered):
                return canonical
    return None


def _extract_named_value(text: str, labels: list[str]) -> str | None:
    label_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"\b(?:{label_pattern})\s*(?:is|to|=|:)?\s*([A-Za-z0-9][A-Za-z0-9 /-]{{1,80}})",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    value = re.split(r"\b(?:and|with|qty|quantity|unit|location|area)\b", match.group(1), flags=re.IGNORECASE)[0]
    return value.strip(" .,!") or None


def _extract_location(text: str) -> str | None:
    patterns = [
        r"((?:Tower|Block)\s+[A-Z0-9]+(?:\s+Floor\s+\d+)?)",
        r"(Floor\s+\d+)",
        r"(Basement(?:\s+\d+)?)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def _extract_trade_counts(lowered: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for trade in TRADE_TERMS:
        match = re.search(rf"\b(?:{re.escape(trade)}s?)\s*(?:is|to|=)?\s*(\d+)\b", lowered)
        if not match:
            match = re.search(rf"\b(\d+)\s+{re.escape(trade)}s?\b", lowered)
        if match:
            count_group = 1 if match.lastindex == 1 else 1
            counts[trade] = int(match.group(count_group))
    return counts


def _extract_material_term(lowered: str) -> str | None:
    material_aliases = {
        "aggregate": {"aggregate", "aggregates"},
        "brick": {"brick", "bricks"},
        "cement": {"cement"},
        "paint": {"paint"},
        "sand": {"sand"},
        "steel": {"steel", "tmt", "rebar", "saria", "steel bar", "steel bars", "rod", "rods"},
        "tiles": {"tiles", "tile"},
    }
    for material, aliases in material_aliases.items():
        for alias in sorted(aliases, key=len, reverse=True):
            if re.search(rf"\b{re.escape(alias)}\b", lowered):
                return material
    for material in sorted(MATERIAL_TERMS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(material)}\b", lowered):
            return material
    return None


def _extract_activity_term(lowered: str) -> str | None:
    base_activity_aliases = {
        "bar bending": {"bar bending", "barbending"},
        "beam casting": {"beam casting", "beam cast", "beam concreting", "beam pour", "beam pouring"},
        "blockwork": {"blockwork", "block work", "block masonry"},
        "brickwork": {"brickwork", "brick work", "brick masonry"},
        "column casting": {"column casting", "column cast", "column concreting", "column pour", "column pouring"},
        "concreting": {
            "casting",
            "casted",
            "concrete",
            "concrete pour",
            "concrete poured",
            "concrete pouring",
            "concreting",
            "pouring",
            "rcc",
            "rcc work",
        },
        "excavation": {"excavation", "excavating"},
        "footing casting": {
            "footing casting",
            "footing cast",
            "footing concreting",
            "footing pour",
            "footing pouring",
            "foundation casting",
            "foundation concreting",
        },
        "painting": {"painting", "paint work"},
        "plastering": {"plastering", "plaster"},
        "shuttering": {"shuttering", "formwork", "form work"},
        "slab casting": {"slab casting", "slab cast", "slab concreting", "slab pour", "slab pouring", "slab"},
        "steel fixing": {"steel fixing", "rebar fixing", "tmt fixing"},
        "tiling": {"tiling", "tile work"},
        "wall casting": {"wall casting", "wall cast", "wall concreting", "wall pour", "wall pouring"},
        "waterproofing": {"waterproofing", "water proofing"},
    }
    activity_aliases = merge_alias_maps(MASTER_ACTIVITY_ALIASES, base_activity_aliases)
    for activity, aliases in activity_aliases.items():
        for alias in sorted(aliases, key=len, reverse=True):
            if re.search(rf"\b{re.escape(alias)}\b", lowered):
                return activity
    return None


def _build_corrected_confirmation_prompt(intent: str, pending_data: dict) -> str:
    return (
        f"Updated. Here is the corrected {_readable_intent(intent)} entry:\n"
        f"{_summarize_pending_data(pending_data)}\n\n"
        "Reply Yes to save it, or send another correction."
    )


def _build_completed_missing_information_prompt(intent: str, pending_data: dict) -> str:
    return (
        f"Thanks. I now have the details for this {_readable_intent(intent)} entry:\n"
        f"{_summarize_pending_data(pending_data)}\n\n"
        "Reply Yes to save it, or tell me what to change."
    )


def _build_activity_verified_confirmation_prompt(
    activity_name: str,
    intent: str,
    pending_data: dict,
) -> str:
    return (
        f"Thanks. I'll record this activity as \"{activity_name}\" for this company.\n\n"
        f"Here is the {_readable_intent(intent)} entry:\n"
        f"{_summarize_pending_data(pending_data)}\n\n"
        "Reply Yes to save it, or tell me what to change."
    )


def _build_activity_verified_missing_information_prompt(
    activity_name: str,
    intent: str,
    remaining_missing: list[str],
) -> str:
    readable_missing = ", ".join(_humanize_missing_field(field) for field in remaining_missing)
    return (
        f"Thanks. I'll record this activity as \"{activity_name}\" for this company. "
        f"I still need {readable_missing} for this {_readable_intent(intent)} entry. "
        "Please send just that detail."
    )


def _build_missing_information_followup_prompt(
    intent: str,
    remaining_missing: list[str],
    *,
    understood: dict,
) -> str:
    readable_missing = ", ".join(_humanize_missing_field(field) for field in remaining_missing)
    if understood:
        return (
            f"Got it. I still need {readable_missing} for this "
            f"{_readable_intent(intent)} entry. Please send just that detail."
        )
    return (
        f"I still need {readable_missing} for this {_readable_intent(intent)} entry. "
        "Please send the missing detail in a simple reply."
    )


def _summarize_pending_data(pending_data: dict) -> str:
    if "trade_counts" in pending_data:
        trade_counts = pending_data.get("trade_counts") or {}
        location = pending_data.get("location")
        location_text = f" at {location}" if location else ""
        return f"Manpower: {_format_trade_counts(trade_counts)}{location_text}."

    if "material" in pending_data:
        material = pending_data.get("material")
        quantity = _format_quantity(pending_data.get("quantity"))
        unit = pending_data.get("unit")
        location = pending_data.get("location")
        location_text = f" at {location}" if location else ""
        return f"Material: {quantity} {unit} of {material}{location_text}."

    if "activity" in pending_data:
        activity = pending_data.get("activity")
        quantity = _format_quantity(pending_data.get("quantity"))
        unit = pending_data.get("unit")
        location = pending_data.get("location")
        calculation_summary = format_calculation_summary(pending_data)
        base_summary = f"Progress: {activity}, {quantity} {unit} at {location}."
        return f"{base_summary}\n{calculation_summary}" if calculation_summary else base_summary

    return "I found the structured details, but they need review before saving."


def _build_progress_parse_summary(extracted_data: dict, missing_fields: list[str]) -> str:
    if missing_fields:
        missing_text = ", ".join(_humanize_missing_field(field) for field in missing_fields)
        return f"I understood this as progress, but I still need {missing_text}."

    activity = extracted_data.get("activity")
    quantity = _format_quantity(extracted_data.get("quantity"))
    unit = extracted_data.get("unit")
    location = extracted_data.get("location")
    calculation_summary = format_calculation_summary(extracted_data)
    base_summary = f"I read this as progress: {activity}, {quantity} {unit} at {location}."
    return f"{base_summary} {calculation_summary}" if calculation_summary else base_summary


def _humanize_missing_field(field: str) -> str:
    labels = {
        "dimensions": "dimensions so I can calculate concrete volume",
        "trade_counts": "worker count by trade",
    }
    return labels.get(field, field.replace("_", " "))


def _readable_intent(intent: str) -> str:
    labels = {
        "material_issued": "material issued",
        "material_received": "material received",
        "manpower": "manpower",
        "progress": "progress",
    }
    return labels.get(intent, intent.replace("_", " "))


def _format_trade_counts(trade_counts: dict) -> str:
    return ", ".join(
        f"{worker_count} {trade_name}"
        for trade_name, worker_count in sorted(trade_counts.items())
    )


def _format_quantity(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, Decimal) and value == value.to_integral_value():
        return str(int(value))
    return str(value)


def _resolve_single_project_for_user(db: Session, user: User) -> Project | None:
    available_projects = _projects_available_to_user(db, user)
    if len(available_projects) == 1:
        return available_projects[0]
    return None


def _projects_available_to_user(db: Session, user: User) -> list[Project]:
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


@dataclass(frozen=True)
class ProjectMatchResult:
    status: str
    project: Project | None = None


def _match_project_from_text(
    db: Session,
    user: User,
    project_selection_text: str | None,
) -> ProjectMatchResult:
    text = _normalize_project_text(project_selection_text)
    if not text:
        return ProjectMatchResult(status="no_match")

    projects = _projects_available_to_user(db, user)
    exact_matches = [
        project
        for project in projects
        if text in {_normalize_project_text(project.code), _normalize_project_text(project.name)}
    ]
    if len(exact_matches) == 1:
        return ProjectMatchResult(status="matched", project=exact_matches[0])
    if len(exact_matches) > 1:
        return ProjectMatchResult(status="ambiguous")

    partial_matches = [
        project
        for project in projects
        if _project_text_matches(text, project.name) or _project_text_matches(text, project.code)
    ]
    if len(partial_matches) == 1:
        return ProjectMatchResult(status="matched", project=partial_matches[0])
    if len(partial_matches) > 1:
        return ProjectMatchResult(status="ambiguous")

    return ProjectMatchResult(status="no_match")


def _project_text_matches(text: str, candidate: str | None) -> bool:
    candidate_text = _normalize_project_text(candidate)
    return bool(candidate_text and (text in candidate_text or candidate_text in text))


def _normalize_project_text(value: str | None) -> str:
    return " ".join((value or "").strip().lower().replace("-", " ").split())


def _build_project_selection_prompt(db: Session, user: User) -> str:
    projects = _projects_available_to_user(db, user)
    if not projects:
        return (
            "I can save this update, but I could not find an active project for your user. "
            "Please ask your company admin to assign you to a project."
        )

    project_options = []
    for project in projects[:6]:
        label = project.code if project.code else project.name
        project_options.append(f"{project.name} ({label})")

    option_text = "; ".join(project_options)
    return (
        "I can save this update, but I need to know which project it belongs to. "
        f"Please reply with the project name or code. Available projects: {option_text}."
    )


def _user_can_save_intent(
    db: Session,
    user: User,
    project: Project,
    intent: str,
) -> bool:
    if user.role in {"owner", "admin", "company_admin"}:
        return True

    assignment = db.scalar(
        select(ProjectUser)
        .where(ProjectUser.project_id == project.id)
        .where(ProjectUser.user_id == user.id)
    )
    if not assignment:
        return False

    if intent == "progress":
        return assignment.can_enter_progress
    if intent == "manpower":
        return assignment.can_enter_manpower
    if intent in {"material_received", "material_issued"}:
        return assignment.can_enter_materials

    return False


def _save_state_to_reporting_records(
    db: Session,
    state: AssistantConversationState,
    project: Project,
) -> int:
    data = state.pending_data or {}
    work_date = _project_today(project)

    if state.pending_intent == "progress":
        db.add(
            ProgressEntry(
                company_id=project.company_id,
                project_id=project.id,
                entered_by=state.user_id,
                source_whatsapp_message_id=state.whatsapp_message_id,
                assistant_conversation_state_id=state.id,
                activity_name=data.get("activity") or "Unspecified activity",
                location_text=data.get("location"),
                quantity=_decimal(data.get("quantity")),
                unit_symbol=data.get("unit"),
                calculated_quantity=_optional_decimal(data.get("calculated_quantity")),
                calculated_unit_symbol=data.get("calculated_unit"),
                calculation_method=data.get("calculation_method"),
                calculation_inputs=data.get("calculation_inputs"),
                work_date=work_date,
                status="confirmed",
                original_text=data.get("original_text"),
            )
        )
        return 1

    if state.pending_intent == "manpower":
        trade_counts = data.get("trade_counts") or {}
        for trade_name, worker_count in trade_counts.items():
            db.add(
                ManpowerEntry(
                    company_id=project.company_id,
                    project_id=project.id,
                    entered_by=state.user_id,
                    source_whatsapp_message_id=state.whatsapp_message_id,
                    assistant_conversation_state_id=state.id,
                    trade_name=trade_name,
                    worker_count=int(worker_count),
                    location_text=data.get("location"),
                    work_date=work_date,
                    status="confirmed",
                    original_text=data.get("original_text"),
                )
            )
        return len(trade_counts)

    if state.pending_intent in {"material_received", "material_issued"}:
        transaction_type = "received" if state.pending_intent == "material_received" else "issued"
        quantity = _decimal(data.get("quantity"))
        unit_symbol = data.get("unit") or "unit"
        material_name = data.get("material") or "Unspecified material"
        db.add(
            MaterialTransaction(
                company_id=project.company_id,
                project_id=project.id,
                entered_by=state.user_id,
                source_whatsapp_message_id=state.whatsapp_message_id,
                assistant_conversation_state_id=state.id,
                transaction_type=transaction_type,
                material_name=material_name,
                quantity=quantity,
                unit_symbol=unit_symbol,
                location_text=data.get("location"),
                transaction_date=work_date,
                status="confirmed",
                proof_status="not_attached",
                original_text=data.get("original_text"),
            )
        )
        _update_stock_balance(
            db=db,
            project=project,
            material_name=material_name,
            unit_symbol=unit_symbol,
            transaction_type=transaction_type,
            quantity=quantity,
        )
        return 1

    return 0


def _update_stock_balance(
    db: Session,
    project: Project,
    material_name: str,
    unit_symbol: str,
    transaction_type: str,
    quantity: Decimal,
) -> None:
    balance = db.scalar(
        select(MaterialStockBalance)
        .where(MaterialStockBalance.project_id == project.id)
        .where(MaterialStockBalance.material_name == material_name)
        .where(MaterialStockBalance.unit_symbol == unit_symbol)
    )
    if not balance:
        balance = MaterialStockBalance(
            company_id=project.company_id,
            project_id=project.id,
            material_name=material_name,
            unit_symbol=unit_symbol,
            total_received=Decimal("0"),
            total_issued=Decimal("0"),
            current_balance=Decimal("0"),
        )
        db.add(balance)

    if transaction_type == "received":
        balance.total_received += quantity
        balance.current_balance += quantity
    else:
        balance.total_issued += quantity
        balance.current_balance -= quantity
    balance.updated_at = datetime.utcnow()


def _decimal(value) -> Decimal:
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def _optional_decimal(value) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _project_today(project: Project):
    try:
        timezone = ZoneInfo(project.timezone)
    except Exception:
        timezone = ZoneInfo("Asia/Kolkata")
    return datetime.now(timezone).date()
