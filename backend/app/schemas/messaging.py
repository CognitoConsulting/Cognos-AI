from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMBaseModel


class MessagingIdentityCreate(BaseModel):
    user_id: UUID
    provider_name: str = Field(default="telegram", min_length=2, max_length=80)
    provider_user_id: str = Field(min_length=1, max_length=120)
    provider_chat_id: str = Field(min_length=1, max_length=120)
    display_name: str | None = Field(default=None, max_length=255)
    status: str = Field(default="active", max_length=50)


class MessagingIdentityUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=255)
    status: str | None = Field(default=None, max_length=50)


class MessagingIdentityRead(ORMBaseModel):
    id: UUID
    company_id: UUID
    user_id: UUID
    provider_name: str
    provider_user_id: str
    provider_chat_id: str
    display_name: str | None
    status: str
    created_at: datetime
    updated_at: datetime
