import enum
from datetime import datetime, date
from sqlalchemy import (String, Integer, Text, Date, DateTime, Boolean, Float,
                        ForeignKey, Enum)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


# ---------- Enums ----------
class Role(str, enum.Enum):
    student = "student"
    faculty = "faculty"
    dept_admin = "dept_admin"
    super_admin = "super_admin"


class NoticeCategory(str, enum.Enum):
    general = "general"
    exam = "exam"
    scholarship = "scholarship"
    event = "event"
    admission = "admission"
    placement = "placement"


# ---------- Core ----------
class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)  # e.g. CSE-AIML
    about: Mapped[str | None] = mapped_column(Text)

    faculty = relationship("Faculty", back_populates="department")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.student)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    semester: Mapped[int | None] = mapped_column(Integer)  # sirf students ke liye
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Faculty(Base):
    __tablename__ = "faculty"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    designation: Mapped[str] = mapped_column(String(100))
    qualification: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(120))
    cabin: Mapped[str | None] = mapped_column(String(50))
    office_hours: Mapped[str | None] = mapped_column(String(100))
    photo_url: Mapped[str | None] = mapped_column(String(255))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))

    department = relationship("Department", back_populates="faculty")


# ---------- Current students ----------
class Notice(Base):
    __tablename__ = "notices"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[NoticeCategory] = mapped_column(
        Enum(NoticeCategory), default=NoticeCategory.general)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))  # None = sabke liye
    semester: Mapped[int | None] = mapped_column(Integer)  # None = sabke liye
    file_path: Mapped[str | None] = mapped_column(String(255))
    posted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    posted_on: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    views: Mapped[int] = mapped_column(Integer, default=0)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    venue: Mapped[str | None] = mapped_column(String(150))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    organizer: Mapped[str | None] = mapped_column(String(120))  # club / society
    registration_link: Mapped[str | None] = mapped_column(String(255))


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(150))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    semester: Mapped[int] = mapped_column(Integer)
    credits: Mapped[int | None] = mapped_column(Integer)
    syllabus_text: Mapped[str | None] = mapped_column(Text)
    syllabus_file: Mapped[str | None] = mapped_column(String(255))


class TimetableEntry(Base):
    __tablename__ = "timetable"
    id: Mapped[int] = mapped_column(primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    semester: Mapped[int] = mapped_column(Integer)
    day: Mapped[str] = mapped_column(String(10))  # Mon, Tue...
    start_time: Mapped[str] = mapped_column(String(5))  # "10:00"
    end_time: Mapped[str] = mapped_column(String(5))
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"))
    faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculty.id"))
    room: Mapped[str | None] = mapped_column(String(30))


class Exam(Base):
    __tablename__ = "exams"
    id: Mapped[int] = mapped_column(primary_key=True)
    exam_type: Mapped[str] = mapped_column(String(50))  # Mid-sem, End-sem, Practical
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    semester: Mapped[int] = mapped_column(Integer)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id"))
    exam_date: Mapped[date] = mapped_column(Date)
    start_time: Mapped[str | None] = mapped_column(String(5))
    venue: Mapped[str | None] = mapped_column(String(100))


class Scholarship(Base):
    __tablename__ = "scholarships"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    eligibility: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[str | None] = mapped_column(String(50))
    start_date: Mapped[date | None] = mapped_column(Date)
    last_date: Mapped[date] = mapped_column(Date)
    apply_link: Mapped[str | None] = mapped_column(String(255))


# ---------- Admission seekers ----------
class Course(Base):
    __tablename__ = "courses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))  # B.Tech CSE (AI & ML)
    duration_years: Mapped[int] = mapped_column(Integer)
    seats: Mapped[int | None] = mapped_column(Integer)
    eligibility: Mapped[str | None] = mapped_column(Text)
    min_percentage: Mapped[float | None] = mapped_column(Float)
    admission_process: Mapped[str | None] = mapped_column(Text)
    tuition_fee_per_year: Mapped[int | None] = mapped_column(Integer)
    other_fee_per_year: Mapped[int | None] = mapped_column(Integer)


class HostelInfo(Base):
    __tablename__ = "hostels"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    gender: Mapped[str] = mapped_column(String(10))  # boys / girls
    capacity: Mapped[int | None] = mapped_column(Integer)
    fee_per_year: Mapped[int | None] = mapped_column(Integer)
    facilities: Mapped[str | None] = mapped_column(Text)
    rules: Mapped[str | None] = mapped_column(Text)


class Infrastructure(Base):
    __tablename__ = "infrastructure"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))  # Library, Labs, Canteen...
    description: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(255))


class Enquiry(Base):
    __tablename__ = "enquiries"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(15))
    email: Mapped[str | None] = mapped_column(String(120))
    course_interest: Mapped[str | None] = mapped_column(String(120))
    message: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="form")  # form / chatbot
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ---------- Chatbot support ----------
class Document(Base):
    """RAG chatbot ke liye upload hui har PDF yahan track hoti hai."""
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    doc_type: Mapped[str] = mapped_column(String(30))  # notice / syllabus / fees / other
    file_path: Mapped[str] = mapped_column(String(255))
    ingested: Mapped[bool] = mapped_column(Boolean, default=False)
    num_chunks: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_on: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ChatLog(Base):
    """Analytics ke liye: kaun se sawal sabse zyada poochhe gaye."""
    __tablename__ = "chat_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    route: Mapped[str | None] = mapped_column(String(30))  # sql / rag / admission / fallback
    answered: Mapped[bool] = mapped_column(Boolean, default=True)
    latency_ms: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DocumentChunk(Base):
    """A searchable piece of text taken from an uploaded PDF."""
    __tablename__ = "document_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    page_number: Mapped[int] = mapped_column(Integer)
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)