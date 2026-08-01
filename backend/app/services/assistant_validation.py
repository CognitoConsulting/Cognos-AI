from __future__ import annotations

import re
from dataclasses import replace
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    Activity,
    ActivitySynonym,
    BOQItem,
    Project,
    ProjectLocation,
    ProjectScheduleItem,
    ProjectUser,
    Unit,
    User,
)
from app.services.assistant_parser import ParsedAssistantMessage


VALIDATABLE_INTENTS = {
    "progress",
    "material_received",
    "material_issued",
}


def apply_knowledgebase_validation(
    db: Session,
    user: User,
    parsed_message: ParsedAssistantMessage,
) -> ParsedAssistantMessage:
    """Attach project/company master-data checks to an assistant parse result.

    The first MVP slice is intentionally non-blocking: it records useful validation
    signals and appends clear confirmation warnings, but it does not prevent a site
    user from saving a real-world update when the project master is still incomplete.
    """
    if parsed_message.intent not in VALIDATABLE_INTENTS:
        return parsed_message
    if not user.company_id:
        return parsed_message

    extracted_data = dict(parsed_message.extracted_data or {})
    validation = _base_validation()
    project = _resolve_single_project_for_user(db, user)
    if not project:
        validation["status"] = "skipped"
        validation["reason"] = "project_selection_required"
        extracted_data["knowledgebase_validation"] = validation
        return replace(parsed_message, extracted_data=extracted_data)

    validation["project"] = {
        "id": str(project.id),
        "name": project.name,
        "code": project.code,
    }

    if parsed_message.intent == "progress":
        _validate_progress(db, user, project, extracted_data, validation)

    if parsed_message.intent in {"material_received", "material_issued"}:
        _validate_material(db, user, project, extracted_data, validation)

    validation["status"] = "warning" if validation["warnings"] else "passed"
    extracted_data["knowledgebase_validation"] = validation
    summary = _summary_with_validation(parsed_message.assistant_summary, validation)
    validation_status = (
        "needs_confirmation_with_warnings"
        if parsed_message.validation_status == "needs_confirmation" and validation["warnings"]
        else parsed_message.validation_status
    )
    return replace(
        parsed_message,
        extracted_data=extracted_data,
        assistant_summary=summary,
        validation_status=validation_status,
    )


def _validate_progress(
    db: Session,
    user: User,
    project: Project,
    extracted_data: dict,
    validation: dict,
) -> None:
    activity_name = extracted_data.get("activity")
    unit_symbol = extracted_data.get("unit")
    location_text = extracted_data.get("location")

    activity = _match_activity(db, user.company_id, activity_name)
    if activity:
        extracted_data["activity_id"] = str(activity.id)
        validation["checks"]["activity"] = {
            "status": "matched",
            "activity_id": str(activity.id),
            "name": activity.name,
        }
    elif activity_name and _company_has_configured_activity_master(db, user.company_id):
        validation["checks"]["activity"] = {"status": "unmatched", "value": activity_name}
        validation["warnings"].append(
            f"Activity \"{activity_name}\" is not in the company activity master yet."
        )
    elif activity_name:
        validation["checks"]["activity"] = {
            "status": "not_configured",
            "value": activity_name,
            "detail": "No configured company activity master was found.",
        }

    unit = _match_unit(db, user.company_id, unit_symbol)
    if unit:
        validation["checks"]["unit"] = {
            "status": "matched",
            "unit_id": str(unit.id),
            "symbol": unit.symbol,
        }
    elif unit_symbol and _company_has_units(db, user.company_id):
        validation["checks"]["unit"] = {"status": "unmatched", "value": unit_symbol}
        validation["warnings"].append(
            f"Unit \"{unit_symbol}\" is not in the company unit master."
        )

    if activity and activity.default_unit_id and unit and activity.default_unit_id != unit.id:
        default_unit = db.get(Unit, activity.default_unit_id)
        if default_unit:
            validation["checks"]["activity_unit"] = {
                "status": "mismatch",
                "activity": activity.name,
                "expected_unit": default_unit.symbol,
                "received_unit": unit.symbol,
            }
            validation["warnings"].append(
                f"Activity \"{activity.name}\" usually uses {default_unit.symbol}, "
                f"but this entry uses {unit.symbol}."
            )

    location = _match_location(db, project, location_text)
    if location:
        extracted_data["location_id"] = str(location.id)
        validation["checks"]["location"] = {
            "status": "matched",
            "location_id": str(location.id),
            "name": location.name,
            "code": location.code,
        }
    elif location_text and _project_has_locations(db, project):
        validation["checks"]["location"] = {"status": "unmatched", "value": location_text}
        validation["warnings"].append(
            f"Location \"{location_text}\" is not in the project area master."
        )

    _validate_progress_against_schedule(db, project, activity, activity_name, validation)
    _validate_progress_against_boq(db, project, activity, activity_name, validation)


def _validate_material(
    db: Session,
    user: User,
    project: Project,
    extracted_data: dict,
    validation: dict,
) -> None:
    material_name = extracted_data.get("material")
    unit_symbol = extracted_data.get("unit")

    unit = _match_unit(db, user.company_id, unit_symbol)
    if unit:
        validation["checks"]["unit"] = {
            "status": "matched",
            "unit_id": str(unit.id),
            "symbol": unit.symbol,
        }
    elif unit_symbol and _company_has_units(db, user.company_id):
        validation["checks"]["unit"] = {"status": "unmatched", "value": unit_symbol}
        validation["warnings"].append(
            f"Unit \"{unit_symbol}\" is not in the company unit master."
        )

    boq_materials_exist = db.scalar(
        select(BOQItem.id)
        .where(BOQItem.project_id == project.id)
        .where(BOQItem.material_name.is_not(None))
        .limit(1)
    )
    if not material_name or not boq_materials_exist:
        return

    material_match = db.scalar(
        select(BOQItem)
        .where(BOQItem.project_id == project.id)
        .where(BOQItem.material_name.is_not(None))
        .where(_normalized_like(BOQItem.material_name, material_name))
        .order_by(BOQItem.created_at.desc())
    )
    if material_match:
        validation["checks"]["material"] = {
            "status": "matched",
            "boq_item_id": str(material_match.id),
            "material_name": material_match.material_name,
        }
        return

    validation["checks"]["material"] = {"status": "unmatched", "value": material_name}
    validation["warnings"].append(
        f"Material \"{material_name}\" is not in the project BOQ material list."
    )


def _validate_progress_against_schedule(
    db: Session,
    project: Project,
    activity: Activity | None,
    activity_name: str | None,
    validation: dict,
) -> None:
    schedule_exists = db.scalar(
        select(ProjectScheduleItem.id).where(ProjectScheduleItem.project_id == project.id).limit(1)
    )
    if not schedule_exists or not activity_name:
        return

    query = select(ProjectScheduleItem).where(ProjectScheduleItem.project_id == project.id)
    if activity:
        query = query.where(
            or_(
                ProjectScheduleItem.activity_id == activity.id,
                _normalized_like(ProjectScheduleItem.activity_name, activity.name),
            )
        )
    else:
        query = query.where(_normalized_like(ProjectScheduleItem.activity_name, activity_name))

    schedule_item = db.scalar(query.order_by(ProjectScheduleItem.planned_start_date.asc()))
    if schedule_item:
        validation["checks"]["schedule"] = {
            "status": "matched",
            "schedule_item_id": str(schedule_item.id),
            "activity_name": schedule_item.activity_name,
            "planned_start_date": _date_to_text(schedule_item.planned_start_date),
            "planned_end_date": _date_to_text(schedule_item.planned_end_date),
        }
        return

    validation["checks"]["schedule"] = {"status": "unmatched", "value": activity_name}
    validation["warnings"].append(
        f"Activity \"{activity_name}\" was not found in the project schedule."
    )


def _validate_progress_against_boq(
    db: Session,
    project: Project,
    activity: Activity | None,
    activity_name: str | None,
    validation: dict,
) -> None:
    boq_exists = db.scalar(select(BOQItem.id).where(BOQItem.project_id == project.id).limit(1))
    if not boq_exists or not activity_name:
        return

    query = select(BOQItem).where(BOQItem.project_id == project.id)
    if activity:
        query = query.where(
            or_(
                BOQItem.activity_id == activity.id,
                _normalized_like(BOQItem.item_description, activity.name),
            )
        )
    else:
        query = query.where(_normalized_like(BOQItem.item_description, activity_name))

    boq_item = db.scalar(query.order_by(BOQItem.created_at.desc()))
    if boq_item:
        validation["checks"]["boq"] = {
            "status": "matched",
            "boq_item_id": str(boq_item.id),
            "item_code": boq_item.item_code,
            "item_description": boq_item.item_description,
        }
        return

    validation["checks"]["boq"] = {"status": "unmatched", "value": activity_name}
    validation["warnings"].append(f"Activity \"{activity_name}\" was not found in the project BOQ.")


def _match_activity(
    db: Session,
    company_id: UUID,
    activity_name: str | None,
) -> Activity | None:
    normalized_activity = _normalize_phrase(activity_name)
    if not normalized_activity:
        return None

    activities = list(
        db.scalars(select(Activity).where(Activity.company_id == company_id)).all()
    )
    exact_activity = next(
        (
            activity
            for activity in activities
            if _normalize_phrase(activity.name) == normalized_activity
        ),
        None,
    )
    if exact_activity:
        return exact_activity

    synonyms = db.execute(
        select(Activity, ActivitySynonym.synonym)
        .join(ActivitySynonym, ActivitySynonym.activity_id == Activity.id)
        .where(Activity.company_id == company_id)
    ).all()
    exact_synonym = next(
        (
            activity
            for activity, synonym in synonyms
            if _normalize_phrase(synonym) == normalized_activity
        ),
        None,
    )
    return exact_synonym


def _match_unit(db: Session, company_id: UUID, unit_symbol: str | None) -> Unit | None:
    normalized_unit = _normalize_phrase(unit_symbol)
    if not normalized_unit:
        return None
    return db.scalar(
        select(Unit)
        .where(Unit.company_id == company_id)
        .where(
            or_(
                Unit.symbol.ilike(unit_symbol),
                Unit.name.ilike(unit_symbol),
            )
        )
        .order_by(Unit.created_at.desc())
    )


def _match_location(
    db: Session,
    project: Project,
    location_text: str | None,
) -> ProjectLocation | None:
    normalized_location = _normalize_phrase(location_text)
    if not normalized_location:
        return None
    locations = list(
        db.scalars(
            select(ProjectLocation).where(ProjectLocation.project_id == project.id)
        ).all()
    )
    return next(
        (
            location
            for location in locations
            if normalized_location
            in {_normalize_phrase(location.name), _normalize_phrase(location.code)}
        ),
        None,
    )


def _company_has_units(db: Session, company_id: UUID) -> bool:
    return bool(db.scalar(select(Unit.id).where(Unit.company_id == company_id).limit(1)))


def _company_has_configured_activity_master(db: Session, company_id: UUID) -> bool:
    return bool(
        db.scalar(
            select(Activity.id)
            .where(Activity.company_id == company_id)
            .where(
                or_(
                    Activity.category.is_(None),
                    Activity.category != "user_verified",
                    Activity.default_unit_id.is_not(None),
                )
            )
            .limit(1)
        )
    )


def _project_has_locations(db: Session, project: Project) -> bool:
    return bool(
        db.scalar(select(ProjectLocation.id).where(ProjectLocation.project_id == project.id).limit(1))
    )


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


def _base_validation() -> dict:
    return {
        "status": "pending",
        "source": "project_knowledgebase",
        "project": None,
        "checks": {},
        "warnings": [],
    }


def _summary_with_validation(summary: str | None, validation: dict) -> str | None:
    warnings = validation.get("warnings") or []
    if not warnings:
        return summary
    warning_text = " ".join(warnings[:3])
    suffix = (
        f" Project check: {warning_text} "
        "Please confirm to save anyway, or send a correction."
    )
    return f"{summary or ''}{suffix}".strip()


def _normalized_like(column, value: str):
    normalized_value = _normalize_phrase(value)
    return column.ilike(f"%{normalized_value}%")


def _normalize_phrase(value: str | None) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", (value or "").lower())
    return " ".join(normalized.split())


def _date_to_text(value) -> str | None:
    return value.isoformat() if value else None
