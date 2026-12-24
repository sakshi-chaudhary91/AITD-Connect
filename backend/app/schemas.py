from datetime import datetime, date
from pydantic import (BaseModel, EmailStr, ConfigDict, Field,
                      computed_field, model_validator)
from .models import Role, NoticeCategory
from typing import Annotated, Literal
from datetime import datetime, date, timedelta, timezone
import re
from pydantic import (BaseModel, EmailStr, ConfigDict, Field,
                      computed_field, model_validator, field_validator)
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

# ---------- Timetable ----------
HHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", examples=["10:00"])]
Day = Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class TimetableCreate(BaseModel):
    department_id: int
    semester: int = Field(ge=1, le=8)
    day: Day
    start_time: HHMM
    end_time: HHMM
    subject_id: int | None = None
    faculty_id: int | None = None
    room: str | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def check_times(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class TimetableUpdate(BaseModel):
    department_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=8)
    day: Day | None = None
    start_time: HHMM | None = None
    end_time: HHMM | None = None
    subject_id: int | None = None
    faculty_id: int | None = None
    room: str | None = Field(default=None, max_length=30)


class TimetableOut(BaseModel):
    id: int
    department_id: int
    semester: int
    day: str
    start_time: str
    end_time: str
    subject_id: int | None
    faculty_id: int | None
    room: str | None
    subject_name: str | None = None
    subject_code: str | None = None
    faculty_name: str | None = None


# ---------- Exams ----------
class ExamCreate(BaseModel):
    exam_type: str = Field(min_length=2, max_length=50)  # Mid-sem, End-sem, Practical
    department_id: int | None = None  # None = sabhi departments
    semester: int = Field(ge=1, le=8)
    subject_id: int | None = None
    exam_date: date
    start_time: HHMM | None = None
    venue: str | None = Field(default=None, max_length=100)


class ExamUpdate(BaseModel):
    exam_type: str | None = Field(default=None, min_length=2, max_length=50)
    department_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=8)
    subject_id: int | None = None
    exam_date: date | None = None
    start_time: HHMM | None = None
    venue: str | None = Field(default=None, max_length=100)


class ExamOut(BaseModel):
    id: int
    exam_type: str
    department_id: int | None
    semester: int
    subject_id: int | None
    exam_date: date
    start_time: str | None
    venue: str | None
    subject_name: str | None = None
    subject_code: str | None = None

# ---------- Scholarships ----------
IST = timezone(timedelta(hours=5, minutes=30))


class ScholarshipCreate(BaseModel):
    name: str = Field(min_length=3, max_length=150)
    description: str | None = None
    eligibility: str | None = None
    amount: str | None = Field(default=None, max_length=50)
    start_date: date | None = None
    last_date: date
    apply_link: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def check_dates(self):
        if self.start_date and self.last_date < self.start_date:
            raise ValueError("last_date cannot be before start_date")
        return self


class ScholarshipUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=150)
    description: str | None = None
    eligibility: str | None = None
    amount: str | None = Field(default=None, max_length=50)
    start_date: date | None = None
    last_date: date | None = None
    apply_link: str | None = Field(default=None, max_length=255)


class ScholarshipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    eligibility: str | None
    amount: str | None
    start_date: date | None
    last_date: date
    apply_link: str | None

    @computed_field
    @property
    def days_left(self) -> int:
        return (self.last_date - datetime.now(IST).date()).days

    @computed_field
    @property
    def status(self) -> str:
        today = datetime.now(IST).date()
        if self.last_date < today:
            return "closed"
        if self.start_date and self.start_date > today:
            return "upcoming"
        return "open"


# ---------- Courses ----------
class CourseCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    duration_years: int = Field(ge=1, le=8)
    seats: int | None = Field(default=None, ge=0)
    eligibility: str | None = None
    min_percentage: float | None = Field(default=None, ge=0, le=100)
    admission_process: str | None = None
    tuition_fee_per_year: int | None = Field(default=None, ge=0)
    other_fee_per_year: int | None = Field(default=None, ge=0)


class CourseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    duration_years: int | None = Field(default=None, ge=1, le=8)
    seats: int | None = Field(default=None, ge=0)
    eligibility: str | None = None
    min_percentage: float | None = Field(default=None, ge=0, le=100)
    admission_process: str | None = None
    tuition_fee_per_year: int | None = Field(default=None, ge=0)
    other_fee_per_year: int | None = Field(default=None, ge=0)


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    duration_years: int
    seats: int | None
    eligibility: str | None
    min_percentage: float | None
    admission_process: str | None
    tuition_fee_per_year: int | None
    other_fee_per_year: int | None

    @computed_field
    @property
    def total_fee_per_year(self) -> int | None:
        if self.tuition_fee_per_year is None and self.other_fee_per_year is None:
            return None
        return (self.tuition_fee_per_year or 0) + (self.other_fee_per_year or 0)

    @computed_field
    @property
    def total_course_fee(self) -> int | None:
        yearly = self.total_fee_per_year
        return yearly * self.duration_years if yearly is not None else None


class EligibilityResult(BaseModel):
    course_id: int
    course_name: str
    eligible: bool
    min_percentage: float | None
    note: str

# ---------- Hostels ----------
HostelGender = Literal["boys", "girls"]


class HostelCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    gender: HostelGender
    capacity: int | None = Field(default=None, ge=0)
    fee_per_year: int | None = Field(default=None, ge=0)
    facilities: str | None = None
    rules: str | None = None


class HostelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    gender: HostelGender | None = None
    capacity: int | None = Field(default=None, ge=0)
    fee_per_year: int | None = Field(default=None, ge=0)
    facilities: str | None = None
    rules: str | None = None


class HostelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    gender: str
    capacity: int | None
    fee_per_year: int | None
    facilities: str | None
    rules: str | None


# ---------- Infrastructure ----------
class InfrastructureCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)  # Library, Labs, Canteen...
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=255)


class InfrastructureUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=255)


class InfrastructureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    image_url: str | None


# ---------- Enquiries ----------
def _clean_phone(value: str) -> str:
    """+91, 91, 0 prefix aur spaces hatake 10 digit mobile number deta hai."""
    digits = re.sub(r"[\s\-]", "", value)
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Enter a valid 10-digit Indian mobile number")
    return digits


class EnquiryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str
    email: EmailStr | None = None
    course_interest: str | None = Field(default=None, max_length=120)
    message: str | None = Field(default=None, max_length=1000)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return _clean_phone(value)


class EnquiryReceipt(BaseModel):
    id: int
    message: str


class EnquiryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: str
    email: str | None
    course_interest: str | None
    message: str | None
    source: str
    created_at: datetime

# ---------- Admin: user management ----------
class AdminUserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)
    role: Role = Role.student
    department_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=8)

    @model_validator(mode="after")
    def check_role_rules(self):
        if self.role in (Role.faculty, Role.dept_admin) and self.department_id is None:
            raise ValueError("department_id is required for faculty and dept_admin")
        if self.semester is not None and self.role != Role.student:
            raise ValueError("semester is only for students")
        return self


class AdminUserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    role: Role | None = None
    department_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=8)


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=6, max_length=72)


# ---------- Self-service ----------
class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    department_id: int | None = None
    semester: int | None = Field(default=None, ge=1, le=8)


class ChangePassword(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=72)


class Message(BaseModel):
    detail: str

# ---------- Chatbot documents ----------
DocType = Literal["notice", "syllabus", "fees", "admission", "other"]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    doc_type: str
    file_path: str
    ingested: bool
    num_chunks: int
    uploaded_on: datetime

    @computed_field
    @property
    def file_url(self) -> str:
        return f"/files/{self.file_path}"


class DocumentUploadOut(DocumentOut):
    pages: int
    empty_pages: int
    warning: str | None = None


class ChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    page_number: int
    chunk_index: int
    text: str

# ---------- Chatbot ----------
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class ChatSource(BaseModel):
    kind: str                  # "database" or "document"
    title: str
    page: int | None = None    # only for documents


class ChatResponse(BaseModel):
    answer: str
    sources: list[ChatSource]
    route: str                 # rag, database, fallback, profile, greeting, other or error
    answered: bool             # False when the bot could not find the information
    latency_ms: float


class ChatLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    question: str
    answer: str | None
    route: str | None
    answered: bool
    latency_ms: float | None
    created_at: datetime


class ChatCount(BaseModel):
    label: str
    count: int


class ChatStats(BaseModel):
    days: int
    total_questions: int
    answered: int
    unanswered: int
    answer_rate: float | None          # percent, None when nobody has asked anything yet
    average_latency_ms: float | None
    by_route: list[ChatCount]
    top_unanswered: list[ChatCount]    # questions the bot could not answer, most asked first
    questions_per_day: list[ChatCount]