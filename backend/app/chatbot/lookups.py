"""
Database lookups for the chatbot.

Each function turns rows of the college database into a short plain-text block
that the model can quote. No model is involved here, so dates, fees and
timetables are always exact.
"""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from .. import models

IST = timezone(timedelta(hours=5, minutes=30))
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAY_ORDER = {day: number for number, day in enumerate(DAYS, start=1)}
DAY_ALIASES = {
    "mon": "Mon", "monday": "Mon", "tue": "Tue", "tues": "Tue", "tuesday": "Tue",
    "wed": "Wed", "wednesday": "Wed", "thu": "Thu", "thur": "Thu", "thurs": "Thu",
    "thursday": "Thu", "fri": "Fri", "friday": "Fri", "sat": "Sat", "saturday": "Sat",
    "sun": "Sun", "sunday": "Sun",
}
TOPICS = ("timetable", "exams", "scholarships", "events", "faculty",
          "courses", "hostels", "infrastructure", "subjects")
MAX_ROWS = 40
TITLE_WORDS = {"dr", "prof", "mr", "mrs", "ms", "sir", "madam", "mam", "maam"}


def now_ist() -> datetime:
    return datetime.now(IST)


@dataclass(frozen=True)
class Lookup:
    title: str                    # shown to the student as the source
    text: str | None              # None means the database has no data for this topic
    needs_profile: bool = False   # True when the branch or semester of the student is needed


# ---------- Small helpers ----------
def short(text: str | None, limit: int = 300) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit].rstrip() + "..."


def money(value: int | None) -> str:
    return f"Rs {value:,}" if value is not None else "not listed"


def fmt_date(value) -> str:
    return value.strftime("%d %b %Y (%a)")


def days_text(days_left: int) -> str:
    if days_left == 0:
        return "today"
    return f"in {days_left} days"


def resolve_day(value: str | None, now: datetime) -> str | None:
    """Turn "today", "tomorrow" or a weekday name into Mon..Sun."""
    if not value:
        return None
    key = str(value).strip().lower()
    if key == "today":
        return DAYS[now.weekday()]
    if key == "tomorrow":
        return DAYS[(now.weekday() + 1) % 7]
    return DAY_ALIASES.get(key)


def class_scope(student: dict, semester: int | None):
    """(department_id, semester, label) or None when the profile is incomplete."""
    department_id = student.get("department_id")
    semester = semester or student.get("semester")
    if department_id is None or semester is None:
        return None
    code = student.get("department_code") or "your department"
    return department_id, semester, f"{code}, semester {semester}"


# ---------- Topics ----------
def timetable(db: Session, student: dict, semester, day, now: datetime) -> Lookup:
    scope = class_scope(student, semester)
    if scope is None:
        return Lookup("Timetable", None, needs_profile=True)
    department_id, sem, label = scope

    T, S, F = models.TimetableEntry, models.Subject, models.Faculty
    stmt = (select(T.day, T.start_time, T.end_time, S.name, S.code, F.name, T.room)
            .outerjoin(S, T.subject_id == S.id)
            .outerjoin(F, T.faculty_id == F.id)
            .where(T.department_id == department_id, T.semester == sem))
    if day:
        stmt = stmt.where(T.day == day)
    rows = db.execute(stmt.order_by(case(DAY_ORDER, value=T.day, else_=99), T.start_time)
                      .limit(MAX_ROWS)).all()

    if not rows:
        has_any = db.scalar(select(T.id).where(T.department_id == department_id,
                                               T.semester == sem).limit(1))
        if has_any is None:
            return Lookup("Timetable", None)  # no timetable entered at all
        return Lookup("Timetable", f"No classes are scheduled on {day} for {label}.")

    lines = []
    for row_day, start, end, subject, code, faculty, room in rows:
        lines.append(f"{row_day} {start}-{end}: {subject or 'Class'}"
                     + (f" ({code})" if code else "")
                     + f", faculty: {faculty or 'not listed'}, room: {room or 'not listed'}")
    only = f" ({day} only)" if day else ""
    return Lookup("Timetable", f"Timetable for {label}{only}:\n" + "\n".join(lines))


def exams(db: Session, student: dict, semester, now: datetime) -> Lookup:
    scope = class_scope(student, semester)
    if scope is None:
        return Lookup("Exam schedule", None, needs_profile=True)
    department_id, sem, label = scope

    today = now.date()
    E, S = models.Exam, models.Subject
    audience = (E.semester == sem,
                or_(E.department_id == department_id, E.department_id.is_(None)))
    rows = db.execute(select(E.exam_type, E.exam_date, E.start_time, E.venue, S.name, S.code)
                      .outerjoin(S, E.subject_id == S.id)
                      .where(*audience, E.exam_date >= today)
                      .order_by(E.exam_date, E.start_time).limit(MAX_ROWS)).all()

    if not rows:
        if db.scalar(select(E.id).where(*audience).limit(1)) is None:
            return Lookup("Exam schedule", None)
        return Lookup("Exam schedule", f"There are no upcoming exams for {label}.")

    lines = []
    for exam_type, exam_date, start, venue, subject, code in rows:
        lines.append(f"{fmt_date(exam_date)}, {days_text((exam_date - today).days)}: "
                     f"{exam_type} - {subject or 'all subjects'}"
                     + (f" ({code})" if code else "")
                     + f", time: {start or 'not listed'}, venue: {venue or 'not listed'}")
    return Lookup("Exam schedule", f"Upcoming exams for {label}:\n" + "\n".join(lines))


def scholarships(db: Session, now: datetime) -> Lookup:
    today = now.date()
    S = models.Scholarship
    rows = db.scalars(select(S).where(S.last_date >= today)
                      .order_by(S.last_date).limit(MAX_ROWS)).all()
    if not rows:
        if db.scalar(select(S.id).limit(1)) is None:
            return Lookup("Scholarships", None)
        return Lookup("Scholarships", "There is no open or upcoming scholarship right now.")

    lines = []
    for item in rows:
        left = (item.last_date - today).days
        status = (f"opens on {fmt_date(item.start_date)}"
                  if item.start_date and item.start_date > today else "open now")
        deadline = "the last day is today" if left == 0 else f"{left} days left"
        lines.append(f"{item.name}: {status}, last date {fmt_date(item.last_date)} ({deadline}), "
                     f"amount: {item.amount or 'not listed'}, "
                     f"eligibility: {short(item.eligibility) or 'not listed'}, "
                     f"apply at: {item.apply_link or 'not listed'}")
    return Lookup("Scholarships", "Open and upcoming scholarships:\n" + "\n".join(lines))


def events(db: Session, now: datetime) -> Lookup:
    today = now.date()
    E = models.Event
    last_day = func.coalesce(E.end_date, E.start_date)
    rows = db.scalars(select(E).where(last_day >= today)
                      .order_by(E.start_date).limit(MAX_ROWS)).all()
    if not rows:
        if db.scalar(select(E.id).limit(1)) is None:
            return Lookup("Events", None)
        return Lookup("Events", "There are no upcoming events right now.")

    lines = []
    for item in rows:
        when = fmt_date(item.start_date)
        if item.end_date and item.end_date != item.start_date:
            when += f" to {fmt_date(item.end_date)}"
        lines.append(f"{item.title}: {when}, venue: {item.venue or 'not listed'}, "
                     f"organiser: {item.organizer or 'not listed'}, "
                     f"registration: {item.registration_link or 'not listed'}")
    return Lookup("Events", "Upcoming events:\n" + "\n".join(lines))


def faculty(db: Session, student: dict, name: str | None) -> Lookup:
    F, D = models.Faculty, models.Department
    stmt = (select(F.name, F.designation, F.qualification, F.email, F.cabin, F.office_hours, D.code)
            .join(D, D.id == F.department_id))

    words = [w for w in re.split(r"[\s.]+", name or "") if len(w) > 1 and w.lower() not in TITLE_WORDS]
    if words:
        for word in words:  # every word of the name must match
            stmt = stmt.where(F.name.ilike(f"%{word}%"))
    elif student.get("department_id") is not None:
        stmt = stmt.where(F.department_id == student["department_id"])

    rows = db.execute(stmt.order_by(F.name).limit(MAX_ROWS)).all()
    if not rows:
        if words and db.scalar(select(F.id).limit(1)) is not None:
            return Lookup("Faculty", f"No faculty member matching '{name}' was found.")
        return Lookup("Faculty", None)

    lines = [f"{n}: {designation}, department {code}, qualification: {qualification or 'not listed'}, "
             f"email: {email or 'not listed'}, cabin: {cabin or 'not listed'}, "
             f"office hours: {office_hours or 'not listed'}"
             for n, designation, qualification, email, cabin, office_hours, code in rows]
    return Lookup("Faculty", "Faculty members:\n" + "\n".join(lines))


def courses(db: Session, name: str | None) -> Lookup:
    C = models.Course
    stmt = select(C)
    if name:
        stmt = stmt.where(C.name.ilike(f"%{name.strip()}%"))
    rows = db.scalars(stmt.order_by(C.name).limit(MAX_ROWS)).all()
    if not rows:
        return Lookup("Courses and fees", None)

    lines = []
    for c in rows:
        total = None
        if c.tuition_fee_per_year is not None or c.other_fee_per_year is not None:
            total = (c.tuition_fee_per_year or 0) + (c.other_fee_per_year or 0)
        lines.append(
            f"{c.name}: {c.duration_years} years, seats: {c.seats if c.seats is not None else 'not listed'}, "
            f"minimum percentage: {c.min_percentage if c.min_percentage is not None else 'not listed'}, "
            f"tuition fee per year: {money(c.tuition_fee_per_year)}, "
            f"other fees per year: {money(c.other_fee_per_year)}, "
            f"total fee per year: {money(total)}, "
            f"eligibility: {short(c.eligibility) or 'not listed'}, "
            f"admission process: {short(c.admission_process) or 'not listed'}")
    return Lookup("Courses and fees", "Courses:\n" + "\n".join(lines))


def hostels(db: Session) -> Lookup:
    H = models.HostelInfo
    rows = db.scalars(select(H).order_by(H.gender, H.name).limit(MAX_ROWS)).all()
    if not rows:
        return Lookup("Hostels", None)
    lines = [f"{h.name} ({h.gender}): capacity: {h.capacity if h.capacity is not None else 'not listed'}, "
             f"fee per year: {money(h.fee_per_year)}, facilities: {short(h.facilities) or 'not listed'}, "
             f"rules: {short(h.rules) or 'not listed'}" for h in rows]
    return Lookup("Hostels", "Hostels:\n" + "\n".join(lines))


def infrastructure(db: Session) -> Lookup:
    I = models.Infrastructure
    rows = db.scalars(select(I).order_by(I.name).limit(MAX_ROWS)).all()
    if not rows:
        return Lookup("Campus facilities", None)
    lines = [f"{i.name}: {short(i.description) or 'no description'}" for i in rows]
    return Lookup("Campus facilities", "Campus facilities:\n" + "\n".join(lines))


def subjects(db: Session, student: dict, semester, name: str | None) -> Lookup:
    S = models.Subject
    if name:
        like = f"%{name.strip()}%"
        stmt = select(S).where(or_(S.name.ilike(like), S.code.ilike(like)))
        if student.get("department_id") is not None:
            stmt = stmt.where(S.department_id == student["department_id"])
        heading = f"Subjects matching '{name}':"
    else:
        scope = class_scope(student, semester)
        if scope is None:
            return Lookup("Subjects", None, needs_profile=True)
        department_id, sem, label = scope
        stmt = select(S).where(S.department_id == department_id, S.semester == sem)
        heading = f"Subjects for {label}:"

    rows = db.scalars(stmt.order_by(S.semester, S.code).limit(MAX_ROWS)).all()
    if not rows:
        return Lookup("Subjects", None)

    lines = []
    for s in rows:
        credits = f"{s.credits} credits" if s.credits is not None else "credits not listed"
        syllabus = f", syllabus: {short(s.syllabus_text, 600)}" if s.syllabus_text else ""
        lines.append(f"{s.code} {s.name}: semester {s.semester}, {credits}{syllabus}")
    return Lookup("Subjects", heading + "\n" + "\n".join(lines))


# ---------- Entry point ----------
def run_lookup(db: Session, topic: str, student: dict, filters: dict,
               now: datetime | None = None) -> Lookup:
    now = now or now_ist()
    semester = filters.get("semester")
    day = resolve_day(filters.get("day"), now)
    name = filters.get("name")

    if topic == "timetable":
        return timetable(db, student, semester, day, now)
    if topic == "exams":
        return exams(db, student, semester, now)
    if topic == "scholarships":
        return scholarships(db, now)
    if topic == "events":
        return events(db, now)
    if topic == "faculty":
        return faculty(db, student, name)
    if topic == "courses":
        return courses(db, name)
    if topic == "hostels":
        return hostels(db)
    if topic == "infrastructure":
        return infrastructure(db)
    if topic == "subjects":
        return subjects(db, student, semester, name)
    return Lookup(topic, None)