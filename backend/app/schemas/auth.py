from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from app.schemas.common import OUT_CONFIG, DisplayName, Password, Timezone


def _normalize_email(email: str) -> str:
    return email.strip().lower()


class RegisterIn(BaseModel):
    """The password is chosen later, on the page the emailed link opens."""

    email: EmailStr
    display_name: DisplayName
    timezone: Timezone = "UTC"
    #: Needed while the server is invite-only (closed beta); ignored otherwise.
    invite_code: str | None = Field(default=None, max_length=64)

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, v: str) -> str:
        return _normalize_email(v)


class LoginIn(BaseModel):
    # Not EmailStr: login only looks the address up. Format rules live on RegisterIn, so an
    # account a stricter validator would now reject can still sign in.
    email: str = Field(max_length=320)
    password: str = Field(max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, v: str) -> str:
        return _normalize_email(v)


class UserOut(BaseModel):
    model_config = OUT_CONFIG

    id: UUID
    email: str
    display_name: str
    timezone: str
    email_verified: bool
    has_password: bool
    #: When the account will be deleted, if the user asked for it.
    deletion_scheduled_for: datetime | None = Field(validation_alias="purge_after")
    #: When the account was made (the web app offers installing it after a few days).
    created_at: datetime
    #: False until the welcome flow is finished or skipped.
    onboarded: bool


class DeletionIn(BaseModel):
    #: Required for accounts with a password; others confirm through an emailed link.
    password: str | None = Field(default=None, max_length=200)


class DeletionOut(BaseModel):
    #: "scheduled" or "confirm_sent".
    status: str
    purge_after: datetime | None = None


class StatusOut(BaseModel):
    """The answer of endpoints that send email: the same whatever the address."""

    status: str


Token = Annotated[str, StringConstraints(max_length=200)]


class TokenIn(BaseModel):
    token: Token


class CompleteSignupIn(BaseModel):
    token: Token
    password: Password


class EmailIn(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, v: str) -> str:
        return _normalize_email(v)


class ResetPasswordIn(BaseModel):
    token: Token
    password: Password


class EmailChangeIn(BaseModel):
    new_email: EmailStr
    #: Required when the account has a password.
    password: str | None = Field(default=None, max_length=128)

    @field_validator("new_email", mode="before")
    @classmethod
    def _email(cls, v: str) -> str:
        return _normalize_email(v)


class UserUpdate(BaseModel):
    display_name: DisplayName | None = None
    timezone: Timezone | None = None


class PasswordChangeIn(BaseModel):
    #: Required when the account already has a password.
    current_password: str | None = Field(default=None, max_length=128)
    new_password: Password


class LinkInfoOut(BaseModel):
    """What the /link-account page shows: which provider, and which account it would join."""

    provider: str
    email: str
    has_password: bool


class LinkAccountIn(BaseModel):
    token: Token
    password: str = Field(max_length=128)


class IdentityOut(BaseModel):
    model_config = OUT_CONFIG

    provider: str
    email: str | None
    created_at: datetime
