from datetime import datetime, date
from pydantic import (BaseModel, EmailStr, ConfigDict, Field,
                      computed_field, model_validator)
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


# ---------- Events ----------
class EventCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = None
    venue: str | None = Field(default=None, max_length=150)
    start_date: date
    end_date: date | None = None
    organizer: str | None = Field(default=None, max_length=120)  # club / society
    registration_link: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def check_dates(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date")
        return self


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = None
    venue: str | None = Field(default=None, max_length=150)
    start_date: date | None = None
    end_date: date | None = None
    organizer: str | None = Field(default=None, max_length=120)
    registration_link: str | None = Field(default=None, max_length=255)


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    venue: str | None
    start_date: date
    end_date: date | None
    organizer: str | None
    registration_link: str | None


# ---------- Faculty ----------
class FacultyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    designation: str = Field(min_length=2, max_length=100)
    qualification: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    cabin: str | None = Field(default=None, max_length=50)
    office_hours: str | None = Field(default=None, max_length=100)
    photo_url: str | None = Field(default=None, max_length=255)
    department_id: int


class FacultyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    designation: str | None = Field(default=None, min_length=2, max_length=100)
    qualification: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    cabin: str | None = Field(default=None, max_length=50)
    office_hours: str | None = Field(default=None, max_length=100)
    photo_url: str | None = Field(default=None, max_length=255)
    department_id: int | None = None


class FacultyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    designation: str
    qualification: str | None
    email: str | None
    cabin: str | None
    office_hours: str | None
    photo_url: str | None
    department_id: int

# ---------- Subjects / Syllabus ----------
class SubjectCreate(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=150)
    department_id: int
    semester: int = Field(ge=1, le=8)
    credits: int | None = Field(default=None, ge=0, le=30)
    syllabus_text: str | None = None


class SubjectUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=20)
    name: str | None = Field(default=None, min_length=2, max_length=150)
    department_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=8)
    credits: int | None = Field(default=None, ge=0, le=30)
    syllabus_text: str | None = None


class SubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    department_id: int
    semester: int
    credits: int | None
    syllabus_text: str | None
    syllabus_file: str | None

    @computed_field
    @property
    def syllabus_url(self) -> str | None:
        return f"/files/{self.syllabus_file}" if self.syllabus_file else None