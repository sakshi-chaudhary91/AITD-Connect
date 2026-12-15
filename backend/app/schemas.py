from datetime import datetime
from pydantic import BaseModel, EmailStr, ConfigDict, Field, computed_field
from .models import Role, NoticeCategory


# ---------- Department ----------
class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=10)
    about: str | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    code: str | None = Field(default=None, min_length=2, max_length=10)
    about: str | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    about: str | None = None


# ---------- Auth / User ----------
class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)
    department_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=8)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: Role
    department_id: int | None
    semester: int | None
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Notices ----------
class NoticeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = None
    category: NoticeCategory | None = None
    department_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=8)


class NoticeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    category: NoticeCategory
    department_id: int | None
    semester: int | None
    file_path: str | None
    posted_by: int | None
    posted_on: datetime
    views: int

    @computed_field
    @property
    def file_url(self) -> str | None:
        return f"/files/{self.file_path}" if self.file_path else None