from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..database import get_db

router = APIRouter(prefix="/faculty", tags=["Faculty"])

manager = require_roles(models.Role.super_admin, models.Role.dept_admin)


def get_faculty_or_404(db: Session, faculty_id: int) -> models.Faculty:
    person = db.get(models.Faculty, faculty_id)
    if not person:
        raise HTTPException(status_code=404, detail="Faculty not found")
    return person


def check_department_permission(user: models.User, department_id: int):
    """Super admin kisi bhi department me kaam kar sakta hai, dept admin sirf apni me."""
    if user.role != models.Role.super_admin and department_id != user.department_id:
        raise HTTPException(status_code=403,
                            detail="You can manage faculty only in your own department")


# ---------- Read (public) ----------
@router.get("", response_model=list[schemas.FacultyOut])
def list_faculty(
    department_id: int | None = None,
    q: str | None = Query(default=None, description="Naam, designation ya qualification me search"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(models.Faculty)
    if department_id is not None:
        stmt = stmt.where(models.Faculty.department_id == department_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(models.Faculty.name.ilike(like),
                              models.Faculty.designation.ilike(like),
                              models.Faculty.qualification.ilike(like)))
    stmt = stmt.order_by(models.Faculty.name).offset(skip).limit(limit)
    return db.scalars(stmt).all()


@router.get("/{faculty_id}", response_model=schemas.FacultyOut)
def get_faculty(faculty_id: int, db: Session = Depends(get_db)):
    return get_faculty_or_404(db, faculty_id)


# ---------- Write (admin) ----------
@router.post("", response_model=schemas.FacultyOut, status_code=status.HTTP_201_CREATED)
def create_faculty(data: schemas.FacultyCreate,
                   user: models.User = Depends(manager),
                   db: Session = Depends(get_db)):
    if not db.get(models.Department, data.department_id):
        raise HTTPException(status_code=400, detail="Invalid department")
    check_department_permission(user, data.department_id)

    person = models.Faculty(**data.model_dump())
    db.add(person)
    db.commit()
    db.refresh(person)
    return person


@router.put("/{faculty_id}", response_model=schemas.FacultyOut)
def update_faculty(faculty_id: int, data: schemas.FacultyUpdate,
                   user: models.User = Depends(manager),
                   db: Session = Depends(get_db)):
    person = get_faculty_or_404(db, faculty_id)
    check_department_permission(user, person.department_id)

    changes = data.model_dump(exclude_unset=True)
    if "department_id" in changes:
        if changes["department_id"] is None or not db.get(models.Department, changes["department_id"]):
            raise HTTPException(status_code=400, detail="Invalid department")
        check_department_permission(user, changes["department_id"])

    for field, value in changes.items():
        setattr(person, field, value)
    db.commit()
    db.refresh(person)
    return person


@router.delete("/{faculty_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_faculty(faculty_id: int,
                   user: models.User = Depends(manager),
                   db: Session = Depends(get_db)):
    person = get_faculty_or_404(db, faculty_id)
    check_department_permission(user, person.department_id)

    in_timetable = db.scalar(select(models.TimetableEntry.id)
                             .where(models.TimetableEntry.faculty_id == faculty_id).limit(1))
    if in_timetable:
        raise HTTPException(status_code=400,
                            detail="Faculty is used in the timetable, remove those entries first")

    db.delete(person)
    db.commit()