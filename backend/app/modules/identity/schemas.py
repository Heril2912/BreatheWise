import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_REGEX = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class UserResponse(BaseModel):
    id: uuid.UUID
    display_name: str
    email: str
    email_verified: bool
    recovery_codes_acknowledged: bool

    model_config = ConfigDict(from_attributes=True)


class RegisterRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=100)
    email: str
    password: str = Field(..., min_length=1)

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, v: str) -> str:
        if isinstance(v, str):
            v = v.strip()
            if not re.match(EMAIL_REGEX, v):
                raise ValueError("Invalid email format")
            return v
        return v


class RegisterResponse(BaseModel):
    user: UserResponse
    recovery_codes: list[str]


class LoginRequest(BaseModel):
    email: str
    password: str = Field(..., min_length=1)

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, v: str) -> str:
        if isinstance(v, str):
            return v.strip()
        return v


class LoginResponse(BaseModel):
    user: UserResponse
    active_household: None = None


class SessionResponse(BaseModel):
    user: UserResponse
    active_household: None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=1)


class RecoverRequest(BaseModel):
    email: str
    recovery_code: str = Field(..., min_length=4)
    new_password: str = Field(..., min_length=1)

    @field_validator("email", mode="before")
    @classmethod
    def clean_email(cls, v: str) -> str:
        if isinstance(v, str):
            return v.strip()
        return v


class RegenerateCodesRequest(BaseModel):
    current_password: str = Field(..., min_length=1)


class RegenerateCodesResponse(BaseModel):
    recovery_codes: list[str]


class LogoutAllRequest(BaseModel):
    current_password: str = Field(..., min_length=1)


class SuccessResponse(BaseModel):
    success: bool = True
    message: str | None = None


class CsrfResponse(BaseModel):
    csrf_token: str


class UserLocationUpdateRequest(BaseModel):
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    accuracy_meters: float | None = Field(default=None, ge=0.0, le=100000.0)
    source: str | None = Field(default="browser_geolocation", max_length=32)
    label: str | None = Field(default=None, max_length=120)
    acquired_at: datetime | None = None
    device_location_enabled: bool | None = None


class UserLocationResponse(BaseModel):
    has_location: bool
    approximate_latitude: float | None = None
    approximate_longitude: float | None = None
    accuracy_meters: float | None = None
    source: str | None = None
    label: str | None = None
    acquired_at: datetime | None = None
    updated_at: datetime | None = None
    device_location_enabled: bool = True
