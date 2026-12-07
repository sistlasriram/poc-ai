from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    name: str
    role: str
    user_id: int


class SemesterCreate(BaseModel):
    semester_name: str = Field(min_length=1, max_length=120)


class SubjectCreate(BaseModel):
    semester_id: int
    subject_name: str = Field(min_length=1, max_length=120)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=3000)
    session_id: str = "default"
    semester_id: int | None = None
    subject_id: int | None = None
    document_ids: list[int] | None = None


class AIConfigUpdate(BaseModel):
    provider: str
    model_name: str
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=1024, ge=64, le=32768)
