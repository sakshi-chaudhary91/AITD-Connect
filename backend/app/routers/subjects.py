from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import get_current_user, require_roles
from ..database import get_db
from .notices import save_pdf, delete_file  # PDF validation aur save wahi reuse

router = APIRouter(prefix="/subjects", tags=["Subjects & Syllabus"])

manager = require_roles(models.Role.super_admin, models.Role.dept_admin)


# ---------- Helpers ----------
def get_subject_or_404(db: Session, subject_id: int) -> models.Subject:
    subject = db.get(models.Subject, subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    return subject


def check_department_permission(user: models.User, department_id: int):
    if user.role != models.Role.super_admin and department_id != user.department_id:
        raise HTTPException(status_code=403,
                            detail="You can manage subjects only in your own department")


def check_duplicate(db: Session, code: str, department_id: int, exclude_id: int | None = None):
    stmt = select(models.Subject.id).where(
        models.Subject.department_id == department_id,
        models.Subject.code == code)
    if exclude_id is not None:
        stmt = stmt.where(models.Subject.id != exclude_id)
    if db.scalar(stmt):
        raise HTTPException(status_code=400,
                            detail="Subject code already exists in this department")


# ---------- Read ----------
@router.get("", response_model=list[schemas.SubjectOut])
def list_subjects(
    department_id: int | None = None,
    semester: int | None = Query(default=None, ge=1, le=8),
    q: str | None = Query(default=None, description="Subject name ya code me search"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(models.Subject)
    if department_id is not None:
        stmt = stmt.where(models.Subject.department_id == department_id)
    if semester is not None:
        stmt = stmt.where(models.Subject.semester == semester)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(models.Subject.name.ilike(like),
                              models.Subject.code.ilike(like)))
    stmt = stmt.order_by(models.Subject.semester, models.Subject.code).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/mine", response_model=list[schemas.SubjectOut])
def my_subjects(user: models.User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """Logged-in student ki apni branch aur semester ke subjects."""
    if user.department_id is None or user.semester is None:
        raise HTTPException(status_code=400,
                            detail="Your profile has no department or semester set")
    stmt = (select(models.Subject)
            .where(models.Subject.department_id == user.department_id,
                   models.Subject.semester == user.semester)
            .order_by(models.Subject.code))
    return db.scalars(stmt).all()


@router.get("/{subject_id}", response_model=schemas.SubjectOut)
def get_subject(subject_id: int, db: Session = Depends(get_db)):
    return get_subject_or_404(db, subject_id)


# ---------- Write (admin) ----------
@router.post("", response_model=schemas.SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(data: schemas.SubjectCreate,
                   user: models.User = Depends(manager),
                   db: Session = Depends(get_db)):
    if not db.get(models.Department, data.department_id):
        raise HTTPException(status_code=400, detail="Invalid department")
    check_department_permission(user, data.department_id)

    code = data.code.upper().strip()
    check_duplicate(db, code, data.department_id)

    subject = models.Subject(**{**data.model_dump(), "code": code})
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return subject


@router.put("/{subject_id}", response_model=schemas.SubjectOut)
def update_subject(subject_id: int, data: schemas.SubjectUpdate,
                   user: models.User = Depends(manager),
                   db: Session = Depends(get_db)):
    subject = get_subject_or_404(db, subject_id)
    check_department_permission(user, subject.department_id)

    changes = data.model_dump(exclude_unset=True)
    if "code" in changes and changes["code"]:
        changes["code"] = changes["code"].upper().strip()
    if "department_id" in changes:
        if changes["department_id"] is None or not db.get(models.Department, changes["department_id"]):
            raise HTTPException(status_code=400, detail="Invalid department")
        check_department_permission(user, changes["department_id"])

    new_code = changes.get("code", subject.code)
    new_dept = changes.get("department_id", subject.department_id)
    check_duplicate(db, new_code, new_dept, exclude_id=subject_id)

    for field, value in changes.items():
        setattr(subject, field, value)
    db.commit()
    db.refresh(subject)
    return subject


@router.post("/{subject_id}/syllabus-file", response_model=schemas.SubjectOut)
def upload_syllabus_file(subject_id: int,
                         file: UploadFile = File(...),
                         user: models.User = Depends(manager),
                         db: Session = Depends(get_db)):
    """Syllabus PDF upload karo. Purani PDF ho to replace ho jati hai."""
    subject = get_subject_or_404(db, subject_id)
    check_department_permission(user, subject.department_id)

    new_name = save_pdf(file)
    old_name = subject.syllabus_file
    subject.syllabus_file = new_name
    db.commit()
    delete_file(old_name)
    db.refresh(subject)
    return subject


@router.delete("/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subject(subject_id: int,
                   user: models.User = Depends(manager),
                   db: Session = Depends(get_db)):
    subject = get_subject_or_404(db, subject_id)
    check_department_permission(user, subject.department_id)

    in_timetable = db.scalar(select(models.TimetableEntry.id)
                             .where(models.TimetableEntry.subject_id == subject_id).limit(1))
    in_exams = db.scalar(select(models.Exam.id)
                         .where(models.Exam.subject_id == subject_id).limit(1))
    if in_timetable or in_exams:
        raise HTTPException(status_code=400,
                            detail="Subject is used in the timetable or exam schedule, remove those entries first")

    delete_file(subject.syllabus_file)
    db.delete(subject)
    db.commit()