from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_current_user, require_roles
from ..database import get_db

router = APIRouter(prefix="/exams", tags=["Exams"])

manager = require_roles(models.Role.super_admin, models.Role.dept_admin)

E = models.Exam
IST = timezone(timedelta(hours=5, minutes=30))
FIELDS = ["exam_type", "department_id", "semester", "subject_id",
          "exam_date", "start_time", "venue"]
REQUIRED = ["exam_type", "semester", "exam_date"]


# ---------- Helpers ----------
def base_stmt():
    S = models.Subject
    return select(E, S.name, S.code).outerjoin(S, E.subject_id == S.id)


def to_out(row) -> schemas.ExamOut:
    e, subject_name, subject_code = row
    return schemas.ExamOut(
        id=e.id, exam_type=e.exam_type, department_id=e.department_id,
        semester=e.semester, subject_id=e.subject_id, exam_date=e.exam_date,
        start_time=e.start_time, venue=e.venue,
        subject_name=subject_name, subject_code=subject_code)


def get_row_or_404(db: Session, exam_id: int):
    row = db.execute(base_stmt().where(E.id == exam_id)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Exam not found")
    return row


def today_ist():
    return datetime.now(IST).date()


def audience(stmt, department_id: int | None):
    """Department filter me 'sabhi departments' wale exams (NULL) bhi shamil hote hain."""
    if department_id is not None:
        stmt = stmt.where(or_(E.department_id == department_id, E.department_id.is_(None)))
    return stmt


def check_permission(user: models.User, department_id: int | None):
    """Super admin kuch bhi; dept admin sirf apni department (sabhi-dept wale exams nahi)."""
    if user.role == models.Role.super_admin:
        return
    if department_id is None or department_id != user.department_id:
        raise HTTPException(status_code=403,
                            detail="You can manage exams only for your own department")


def validate_refs(db: Session, v: dict):
    if v.get("department_id") is not None and not db.get(models.Department, v["department_id"]):
        raise HTTPException(status_code=400, detail="Invalid department")
    if v.get("subject_id") is not None:
        subject = db.get(models.Subject, v["subject_id"])
        if not subject:
            raise HTTPException(status_code=400, detail="Invalid subject")
        if subject.semester != v["semester"]:
            raise HTTPException(status_code=400, detail="Subject does not belong to this semester")
        if v.get("department_id") is not None and subject.department_id != v["department_id"]:
            raise HTTPException(status_code=400, detail="Subject does not belong to this department")


def ordered(stmt):
    return stmt.order_by(E.exam_date, E.start_time)


# ---------- Read ----------
@router.get("", response_model=list[schemas.ExamOut])
def list_exams(
    department_id: int | None = None,
    semester: int | None = Query(default=None, ge=1, le=8),
    exam_type: str | None = Query(default=None, description="Jaise: Mid-sem, End-sem, Practical"),
    upcoming: bool = Query(default=False, description="True = sirf aaj ya uske baad ke exams"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = audience(base_stmt(), department_id)
    if semester is not None:
        stmt = stmt.where(E.semester == semester)
    if exam_type:
        stmt = stmt.where(E.exam_type.ilike(f"%{exam_type.strip()}%"))
    if upcoming:
        stmt = stmt.where(E.exam_date >= today_ist())
    stmt = ordered(stmt).offset(skip).limit(limit)
    return [to_out(r) for r in db.execute(stmt).all()]


@router.get("/mine", response_model=list[schemas.ExamOut])
def my_exams(upcoming: bool = Query(default=True),
             user: models.User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """Logged-in student ke exams (default: sirf aane wale)."""
    if user.department_id is None or user.semester is None:
        raise HTTPException(status_code=400,
                            detail="Your profile has no department or semester set")
    stmt = audience(base_stmt(), user.department_id).where(E.semester == user.semester)
    if upcoming:
        stmt = stmt.where(E.exam_date >= today_ist())
    return [to_out(r) for r in db.execute(ordered(stmt)).all()]


@router.get("/{exam_id}", response_model=schemas.ExamOut)
def get_exam(exam_id: int, db: Session = Depends(get_db)):
    return to_out(get_row_or_404(db, exam_id))


# ---------- Write (admin) ----------
@router.post("", response_model=schemas.ExamOut, status_code=status.HTTP_201_CREATED)
def create_exam(data: schemas.ExamCreate,
                user: models.User = Depends(manager),
                db: Session = Depends(get_db)):
    check_permission(user, data.department_id)
    values = data.model_dump()
    validate_refs(db, values)

    exam = E(**values)
    db.add(exam)
    db.commit()
    return to_out(get_row_or_404(db, exam.id))


@router.put("/{exam_id}", response_model=schemas.ExamOut)
def update_exam(exam_id: int, data: schemas.ExamUpdate,
                user: models.User = Depends(manager),
                db: Session = Depends(get_db)):
    exam = db.get(E, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    check_permission(user, exam.department_id)

    changes = data.model_dump(exclude_unset=True)
    merged = {f: changes.get(f, getattr(exam, f)) for f in FIELDS}

    if any(merged[f] is None for f in REQUIRED):
        raise HTTPException(status_code=400, detail="exam_type, semester and exam_date cannot be empty")

    check_permission(user, merged["department_id"])
    validate_refs(db, merged)

    for field, value in changes.items():
        setattr(exam, field, value)
    db.commit()
    return to_out(get_row_or_404(db, exam_id))


@router.delete("/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exam(exam_id: int,
                user: models.User = Depends(manager),
                db: Session = Depends(get_db)):
    exam = db.get(E, exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    check_permission(user, exam.department_id)
    db.delete(exam)
    db.commit()