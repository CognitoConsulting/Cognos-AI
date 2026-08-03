from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    COMPANY_ADMIN_ROLES,
    get_auth_context,
    get_database_session,
    require_company_admin_access,
    require_company_member,
    require_platform_admin,
)
from app.models import Company, Project, ProjectUser, User
from app.schemas.company import CompanyAISettingsUpdate, CompanyCreate, CompanyRead
from app.schemas.project import ProjectCreate, ProjectRead
from app.schemas.project_user import ProjectUserCreate, ProjectUserRead
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.services.auth import hash_password
from app.services.daily_summary import get_or_create_daily_summary_setting

router = APIRouter(prefix="/companies")


@router.post(
    "",
    response_model=CompanyRead,
    status_code=status.HTTP_201_CREATED,
)
def create_company(
    payload: CompanyCreate,
    _platform_admin: None = Depends(require_platform_admin),
    db: Session = Depends(get_database_session),
) -> Company:
    company = Company(**payload.model_dump())
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


@router.get("", response_model=list[CompanyRead])
def list_companies(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> list[Company]:
    if auth.is_platform_admin:
        return list(db.scalars(select(Company).order_by(Company.created_at.desc())).all())

    if not auth.user:
        return []
    company = db.get(Company, auth.user.company_id)
    if not company:
        return []
    return [company]


@router.get("/{company_id}", response_model=CompanyRead)
def get_company(
    company_id: UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> Company:
    require_company_member(db, company_id, auth)
    company = db.get(Company, company_id)
    if not company:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )
    return company


@router.put("/{company_id}/ai-settings", response_model=CompanyRead)
def update_company_ai_settings(
    company_id: UUID,
    payload: CompanyAISettingsUpdate,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> Company:
    require_company_admin_access(db, company_id, auth)
    company = _require_company(db, company_id)
    company.ai_key_mode = payload.ai_key_mode
    company.ai_subscription_enabled = payload.ai_subscription_enabled
    db.commit()
    db.refresh(company)
    return company


@router.post(
    "/{company_id}/users",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def create_company_user(
    company_id: UUID,
    payload: UserCreate,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> User:
    require_company_admin_access(db, company_id, auth)

    user_data = payload.model_dump(exclude={"password"})
    user = User(
        company_id=company_id,
        password_hash=hash_password(payload.password) if payload.password else None,
        **user_data,
    )
    db.add(user)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User phone or email already exists for this company.",
        ) from exc

    db.refresh(user)
    return user


@router.get("/{company_id}/users", response_model=list[UserRead])
def list_company_users(
    company_id: UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> list[User]:
    require_company_admin_access(db, company_id, auth)

    return list(
        db.scalars(
            select(User)
            .where(User.company_id == company_id)
            .order_by(User.created_at.desc())
        ).all()
    )


@router.patch("/{company_id}/users/{user_id}", response_model=UserRead)
def update_company_user(
    company_id: UUID,
    user_id: UUID,
    payload: UserUpdate,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> User:
    acting_user = require_company_admin_access(db, company_id, auth)
    user = _require_user_in_company(db, company_id, user_id)

    if payload.is_active is not None:
        if acting_user and acting_user.id == user.id and payload.is_active is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate your own account while logged in.",
            )
        user.is_active = payload.is_active

    db.commit()
    db.refresh(user)
    return user


@router.post(
    "/{company_id}/projects",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
)
def create_company_project(
    company_id: UUID,
    payload: ProjectCreate,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> Project:
    require_company_admin_access(db, company_id, auth)

    project = Project(company_id=company_id, **payload.model_dump())
    db.add(project)
    db.flush()
    get_or_create_daily_summary_setting(db, company_id=company_id, project=project)
    db.commit()
    db.refresh(project)
    return project


@router.get("/{company_id}/projects", response_model=list[ProjectRead])
def list_company_projects(
    company_id: UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> list[Project]:
    user = require_company_member(db, company_id, auth)
    if auth.is_platform_admin or (user and user.role in COMPANY_ADMIN_ROLES):
        return list(
            db.scalars(
                select(Project)
                .where(Project.company_id == company_id)
                .order_by(Project.created_at.desc())
            ).all()
        )

    return list(
        db.scalars(
            select(Project)
            .join(ProjectUser, ProjectUser.project_id == Project.id)
            .where(Project.company_id == company_id)
            .where(ProjectUser.user_id == user.id)
            .order_by(Project.created_at.desc())
        ).all()
    )


@router.post(
    "/{company_id}/projects/{project_id}/users",
    response_model=ProjectUserRead,
    status_code=status.HTTP_201_CREATED,
)
def assign_user_to_project(
    company_id: UUID,
    project_id: UUID,
    payload: ProjectUserCreate,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> ProjectUser:
    require_company_admin_access(db, company_id, auth)
    _require_project_in_company(db, company_id, project_id)
    _require_user_in_company(db, company_id, payload.user_id)

    assignment = ProjectUser(project_id=project_id, **payload.model_dump())
    db.add(assignment)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already assigned to this project.",
        ) from exc

    db.refresh(assignment)
    return assignment


@router.get(
    "/{company_id}/projects/{project_id}/users",
    response_model=list[ProjectUserRead],
)
def list_project_users(
    company_id: UUID,
    project_id: UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> list[ProjectUser]:
    require_company_admin_access(db, company_id, auth)
    _require_project_in_company(db, company_id, project_id)

    return list(
        db.scalars(
            select(ProjectUser)
            .where(ProjectUser.project_id == project_id)
            .order_by(ProjectUser.created_at.desc())
        ).all()
    )


@router.delete(
    "/{company_id}/projects/{project_id}/users/{assignment_id}",
    response_model=ProjectUserRead,
)
def remove_user_from_project(
    company_id: UUID,
    project_id: UUID,
    assignment_id: UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_database_session),
) -> ProjectUserRead:
    require_company_admin_access(db, company_id, auth)
    _require_project_in_company(db, company_id, project_id)
    assignment = db.get(ProjectUser, assignment_id)
    if not assignment or assignment.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project assignment not found.",
        )

    deleted_assignment = ProjectUserRead.model_validate(assignment)
    db.delete(assignment)
    db.commit()
    return deleted_assignment


def _require_company(db: Session, company_id: UUID) -> Company:
    company = db.get(Company, company_id)
    if not company:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found.",
        )
    return company


def _require_project_in_company(
    db: Session,
    company_id: UUID,
    project_id: UUID,
) -> Project:
    project = db.get(Project, project_id)
    if not project or project.company_id != company_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found for this company.",
        )
    return project


def _require_user_in_company(
    db: Session,
    company_id: UUID,
    user_id: UUID,
) -> User:
    user = db.get(User, user_id)
    if not user or user.company_id != company_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found for this company.",
        )
    return user
