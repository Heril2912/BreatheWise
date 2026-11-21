import re
import uuid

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
