from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMBaseModel


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    phone: str = Field(min_length=5, max_length=40)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: str
    is_active: bool = True


class UserUpdate(BaseModel):
    is_active: bool | None = None


class UserRead(ORMBaseModel):
    id: UUID
    company_id: UUID
    name: str
    phone: str
    email: str | None
    role: str
    is_active: bool
    created_at: datetime
