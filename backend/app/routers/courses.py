from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..database import get_db

router = APIRouter(prefix="/courses", tags=["Courses & Admission"])

admin_only = require_roles(models.Role.super_admin)
C = models.Course


def get_or_404(db: Session, course_id: int) -> models.Course:
    course = db.get(C, course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return course


def check_name_unique(db: Session, name: str, exclude_id: int | None = None):
    stmt = select(C.id).where(C.name.ilike(name.strip()))
    if exclude_id is not None:
        stmt = stmt.where(C.id != exclude_id)
    if db.scalar(stmt):
        raise HTTPException(status_code=400, detail="A course with this name already exists")


# ---------- Read (public) ----------
@router.get("", response_model=list[schemas.CourseOut])
def list_courses(db: Session = Depends(get_db)):
    return db.scalars(select(C).order_by(C.name)).all()


# NOTE: /compare aur /check-eligibility ko /{course_id} se PEHLE rakhna zaroori hai,
# warna FastAPI "compare" ko course_id samajhne ki koshish karega.
@router.get("/compare", response_model=list[schemas.CourseOut])
def compare_courses(ids: list[int] = Query(..., min_length=2, max_length=4,
                                           description="2 se 4 course ids"),
                    db: Session = Depends(get_db)):
    ids = list(dict.fromkeys(ids))  # duplicate hatao, order rakho
    if len(ids) < 2:
        raise HTTPException(status_code=400, detail="Give at least 2 different course ids")

    found = {c.id: c for c in db.scalars(select(C).where(C.id.in_(ids))).all()}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(status_code=404, detail=f"Course not found: {missing}")
    return [found[i] for i in ids]


@router.get("/check-eligibility", response_model=list[schemas.EligibilityResult])
def check_eligibility(percentage: float = Query(..., ge=0, le=100,
                                                description="12th me kitne percent aaye"),
                      db: Session = Depends(get_db)):
    """Sirf minimum percentage ke hisaab se quick check. Final admission official process pe nirbhar hai."""
    results = []
    for c in db.scalars(select(C).order_by(C.name)).all():
        if c.min_percentage is None:
            eligible = True
            note = "No minimum percentage is listed. Please check the course eligibility details."
        elif percentage >= c.min_percentage:
            eligible = True
            note = f"Your percentage meets the minimum of {c.min_percentage}%. Final admission depends on the official admission process."
        else:
            eligible = False
            note = f"The minimum required percentage is {c.min_percentage}%."
        results.append(schemas.EligibilityResult(
            course_id=c.id, course_name=c.name, eligible=eligible,
            min_percentage=c.min_percentage, note=note))
    return results


@router.get("/{course_id}", response_model=schemas.CourseOut)
def get_course(course_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, course_id)


# ---------- Write (super admin) ----------
@router.post("", response_model=schemas.CourseOut,
             status_code=status.HTTP_201_CREATED, dependencies=[Depends(admin_only)])
def create_course(data: schemas.CourseCreate, db: Session = Depends(get_db)):
    check_name_unique(db, data.name)
    course = C(**data.model_dump())
    db.add(course)
    db.commit()
    db.refresh(course)
    return course


@router.put("/{course_id}", response_model=schemas.CourseOut,
            dependencies=[Depends(admin_only)])
def update_course(course_id: int, data: schemas.CourseUpdate, db: Session = Depends(get_db)):
    course = get_or_404(db, course_id)
    changes = data.model_dump(exclude_unset=True)

    for required in ("name", "duration_years"):
        if required in changes and changes[required] is None:
            raise HTTPException(status_code=400, detail=f"{required} cannot be empty")
    if "name" in changes:
        check_name_unique(db, changes["name"], exclude_id=course_id)

    for field, value in changes.items():
        setattr(course, field, value)
    db.commit()
    db.refresh(course)
    return course


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(admin_only)])
def delete_course(course_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, course_id))
    db.commit()