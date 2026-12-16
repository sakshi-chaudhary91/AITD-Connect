from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_roles
from ..database import get_db

router = APIRouter(prefix="/scholarships", tags=["Scholarships"])

admin_only = require_roles(models.Role.super_admin)

S = models.Scholarship
IST = timezone(timedelta(hours=5, minutes=30))


def today_ist():
    return datetime.now(IST).date()


def get_or_404(db: Session, scholarship_id: int) -> models.Scholarship:
    item = db.get(S, scholarship_id)
    if not item:
        raise HTTPException(status_code=404, detail="Scholarship not found")
    return item


# ---------- Read (public) ----------
@router.get("", response_model=list[schemas.ScholarshipOut])
def list_scholarships(
    status_filter: str | None = Query(default=None, alias="status",
                                      pattern="^(open|upcoming|closed)$",
                                      description="open, upcoming ya closed"),
    q: str | None = Query(default=None, description="Naam ya description me search"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    today = today_ist()
    stmt = select(S)

    if status_filter == "open":
        stmt = stmt.where(S.last_date >= today,
                          or_(S.start_date.is_(None), S.start_date <= today))
    elif status_filter == "upcoming":
        stmt = stmt.where(S.start_date > today)
    elif status_filter == "closed":
        stmt = stmt.where(S.last_date < today)

    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(S.name.ilike(like), S.description.ilike(like)))

    # Closed me naya pehle; baaki me jiski deadline sabse nazdeek hai wo pehle
    order = S.last_date.desc() if status_filter == "closed" else S.last_date.asc()
    return db.scalars(stmt.order_by(order).offset(skip).limit(limit)).all()


@router.get("/{scholarship_id}", response_model=schemas.ScholarshipOut)
def get_scholarship(scholarship_id: int, db: Session = Depends(get_db)):
    return get_or_404(db, scholarship_id)


# ---------- Write (super admin) ----------
@router.post("", response_model=schemas.ScholarshipOut,
             status_code=status.HTTP_201_CREATED, dependencies=[Depends(admin_only)])
def create_scholarship(data: schemas.ScholarshipCreate, db: Session = Depends(get_db)):
    item = S(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/{scholarship_id}", response_model=schemas.ScholarshipOut,
            dependencies=[Depends(admin_only)])
def update_scholarship(scholarship_id: int, data: schemas.ScholarshipUpdate,
                       db: Session = Depends(get_db)):
    item = get_or_404(db, scholarship_id)
    changes = data.model_dump(exclude_unset=True)

    if "last_date" in changes and changes["last_date"] is None:
        raise HTTPException(status_code=400, detail="last_date cannot be empty")

    for field, value in changes.items():
        setattr(item, field, value)

    if item.start_date and item.last_date < item.start_date:
        db.rollback()
        raise HTTPException(status_code=400, detail="last_date cannot be before start_date")

    db.commit()
    db.refresh(item)
    return item


@router.delete("/{scholarship_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(admin_only)])
def delete_scholarship(scholarship_id: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, scholarship_id))
    db.commit()