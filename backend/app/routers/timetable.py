from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, case, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_current_user, require_roles
from ..database import get_db

router = APIRouter(prefix="/timetable", tags=["Timetable"])

manager = require_roles(models.Role.super_admin, models.Role.dept_admin)

T = models.TimetableEntry
IST = timezone(timedelta(hours=5, minutes=30))  # Indian Standard Time
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DAY_ORDER = {d: i for i, d in enumerate(DAYS, start=1)}
FIELDS = ["department_id", "semester", "day", "start_time", "end_time",
          "subject_id", "faculty_id", "room"]
REQUIRED = ["department_id", "semester", "day", "start_time", "end_time"]


# ---------- Helpers ----------
def base_stmt():
    """Timetable ke saath subject aur faculty ka naam bhi laata hai."""
    S, F = models.Subject, models.Faculty
    return (select(T, S.name, S.code, F.name)
            .outerjoin(S, T.subject_id == S.id)
            .outerjoin(F, T.faculty_id == F.id))


def ordered(stmt):
    return stmt.order_by(case(DAY_ORDER, value=T.day, else_=99), T.start_time)


def to_out(row) -> schemas.TimetableOut:
    e, subject_name, subject_code, faculty_name = row
    return schemas.TimetableOut(
        id=e.id, department_id=e.department_id, semester=e.semester, day=e.day,
        start_time=e.start_time, end_time=e.end_time, subject_id=e.subject_id,
        faculty_id=e.faculty_id, room=e.room, subject_name=subject_name,
        subject_code=subject_code, faculty_name=faculty_name)


def get_row_or_404(db: Session, entry_id: int):
    row = db.execute(base_stmt().where(T.id == entry_id)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Timetable entry not found")
    return row


def check_department_permission(user: models.User, department_id: int):
    if user.role != models.Role.super_admin and department_id != user.department_id:
        raise HTTPException(status_code=403,
                            detail="You can manage the timetable only for your own department")


def student_scope(user: models.User):
    if user.department_id is None or user.semester is None:
        raise HTTPException(status_code=400,
                            detail="Your profile has no department or semester set")


def validate_refs(db: Session, v: dict):
    if not db.get(models.Department, v["department_id"]):
        raise HTTPException(status_code=400, detail="Invalid department")
    if v.get("subject_id") is not None:
        subject = db.get(models.Subject, v["subject_id"])
        if not subject:
            raise HTTPException(status_code=400, detail="Invalid subject")
        if subject.department_id != v["department_id"] or subject.semester != v["semester"]:
            raise HTTPException(status_code=400,
                                detail="Subject does not belong to this department and semester")
    if v.get("faculty_id") is not None and not db.get(models.Faculty, v["faculty_id"]):
        raise HTTPException(status_code=400, detail="Invalid faculty")


def check_clashes(db: Session, v: dict, exclude_id: int | None = None):
    """Do slots overlap tab karte hain jab: naya start < purana end AND naya end > purana start."""
    overlap = and_(T.day == v["day"],
                   T.start_time < v["end_time"],
                   T.end_time > v["start_time"])
    if exclude_id is not None:
        overlap = and_(overlap, T.id != exclude_id)

    if db.scalar(select(T.id).where(overlap, T.department_id == v["department_id"],
                                    T.semester == v["semester"]).limit(1)):
        raise HTTPException(status_code=400,
                            detail="Another class is already scheduled for this department and semester at this time")
    if v.get("faculty_id") is not None and db.scalar(
            select(T.id).where(overlap, T.faculty_id == v["faculty_id"]).limit(1)):
        raise HTTPException(status_code=400, detail="This faculty already has a class at this time")
    if v.get("room") and db.scalar(
            select(T.id).where(overlap, T.room == v["room"]).limit(1)):
        raise HTTPException(status_code=400, detail="This room is already booked at this time")


# ---------- Read ----------
@router.get("", response_model=list[schemas.TimetableOut])
def list_timetable(
    department_id: int | None = None,
    semester: int | None = Query(default=None, ge=1, le=8),
    day: schemas.Day | None = None,
    db: Session = Depends(get_db),
):
    stmt = base_stmt()
    if department_id is not None:
        stmt = stmt.where(T.department_id == department_id)
    if semester is not None:
        stmt = stmt.where(T.semester == semester)
    if day:
        stmt = stmt.where(T.day == day)
    return [to_out(r) for r in db.execute(ordered(stmt)).all()]


@router.get("/mine", response_model=list[schemas.TimetableOut])
def my_timetable(day: schemas.Day | None = None,
                 user: models.User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """Logged-in student ka timetable (apni branch aur semester ka)."""
    student_scope(user)
    stmt = base_stmt().where(T.department_id == user.department_id,
                             T.semester == user.semester)
    if day:
        stmt = stmt.where(T.day == day)
    return [to_out(r) for r in db.execute(ordered(stmt)).all()]


@router.get("/today", response_model=list[schemas.TimetableOut])
def my_today(user: models.User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """Aaj ki classes (India ke time ke hisaab se). Sunday ko khaali list aayegi."""
    student_scope(user)
    today = DAYS[datetime.now(IST).weekday()]
    stmt = base_stmt().where(T.department_id == user.department_id,
                             T.semester == user.semester, T.day == today)
    return [to_out(r) for r in db.execute(ordered(stmt)).all()]


@router.get("/{entry_id}", response_model=schemas.TimetableOut)
def get_entry(entry_id: int, db: Session = Depends(get_db)):
    return to_out(get_row_or_404(db, entry_id))


# ---------- Write (admin) ----------
@router.post("", response_model=schemas.TimetableOut, status_code=status.HTTP_201_CREATED)
def create_entry(data: schemas.TimetableCreate,
                 user: models.User = Depends(manager),
                 db: Session = Depends(get_db)):
    check_department_permission(user, data.department_id)
    values = data.model_dump()
    validate_refs(db, values)
    check_clashes(db, values)

    entry = T(**values)
    db.add(entry)
    db.commit()
    return to_out(get_row_or_404(db, entry.id))


@router.put("/{entry_id}", response_model=schemas.TimetableOut)
def update_entry(entry_id: int, data: schemas.TimetableUpdate,
                 user: models.User = Depends(manager),
                 db: Session = Depends(get_db)):
    entry = db.get(T, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Timetable entry not found")
    check_department_permission(user, entry.department_id)

    changes = data.model_dump(exclude_unset=True)
    merged = {f: changes.get(f, getattr(entry, f)) for f in FIELDS}

    if any(merged[f] is None for f in REQUIRED):
        raise HTTPException(status_code=400, detail="department, semester, day and times cannot be empty")
    if merged["end_time"] <= merged["start_time"]:
        raise HTTPException(status_code=400, detail="end_time must be after start_time")

    check_department_permission(user, merged["department_id"])
    validate_refs(db, merged)
    check_clashes(db, merged, exclude_id=entry_id)

    for field, value in changes.items():
        setattr(entry, field, value)
    db.commit()
    return to_out(get_row_or_404(db, entry_id))


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(entry_id: int,
                 user: models.User = Depends(manager),
                 db: Session = Depends(get_db)):
    entry = db.get(T, entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Timetable entry not found")
    check_department_permission(user, entry.department_id)
    db.delete(entry)
    db.commit()